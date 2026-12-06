#!/usr/bin/env python3
"""Gera dados.json: mapas do Ranked (detectados sozinhos) + win rates e counters, pela API oficial do Brawl Stars.
Uso: BS_KEY=xxxx python atualizar_dados.py [--debug]   |   python atualizar_dados.py --demo"""
import os, sys, json, time, sqlite3, random, argparse, urllib.request, urllib.parse, urllib.error
import datetime as dt
from collections import defaultdict
BASE = os.getenv("BS_BASE", "https://bsproxy.royaleapi.dev/v1")  # proxy RoyaleAPI: libere o IP 45.79.218.79 na chave
KEY = "".join(os.getenv("BS_KEY", "").split()).strip("\"'")  # remove espacos, quebras de linha e aspas coladas junto
TIPOS = {"soloRanked", "teamRanked"}  # confira com --debug o nome usado pelo Ranked atual

def get(path):
    for t in range(3):
        try:
            rq = urllib.request.Request(BASE + path, headers={"Authorization": "Bearer " + KEY})
            with urllib.request.urlopen(rq, timeout=20) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            print("ERRO", e.code, path, e.read().decode("utf-8", "ignore")[:200], flush=True)
            if e.code in (400, 401, 403, 404): return None
            time.sleep(2 * (t + 1))
        except Exception as e: print("ERRO", path, e, flush=True); time.sleep(2 * (t + 1))

def coletar(db, paises, n, extra, debug):
    tags = []
    for p in paises:
        tags += [x["tag"] for x in (get(f"/rankings/{p}/players") or {}).get("items", [])][:n]
    visto, tipos, fila = set(), defaultdict(int), list(dict.fromkeys(tags))
    while fila and len(visto) < n * len(paises) + extra:
        tag = fila.pop(0)
        if tag in visto: continue
        visto.add(tag); time.sleep(0.12)
        for it in (get("/players/" + urllib.parse.quote(tag) + "/battlelog") or {}).get("items", []):
            b, ev = it["battle"], it.get("event", {})
            tipos[b.get("type")] += 1
            if b.get("type") not in TIPOS or "teams" not in b or b.get("result") not in ("victory", "defeat"): continue
            meu = next((t for t in b["teams"] if any(p["tag"] == tag for p in t)), None)
            outro = next((t for t in b["teams"] if t is not meu), None)
            if not meu or not outro or not ev.get("id"): continue
            ids = lambda t: [p["brawler"]["id"] for p in t]
            w, l = (meu, outro) if b["result"] == "victory" else (outro, meu)
            chave = it["battleTime"] + "".join(sorted(p["tag"] for t in b["teams"] for p in t))
            db.execute("INSERT OR IGNORE INTO b VALUES(?,?,?,?,?,?,?)", (chave, it["battleTime"], ev.get("mode") or b.get("mode"), ev.get("map"), ev["id"], json.dumps(ids(w)), json.dumps(ids(l))))
            fila += [p["tag"] for t in b["teams"] for p in t if p["tag"] not in visto]
    db.commit()
    print("tipos de batalha vistos:", dict(tipos)) if debug else None

def agregar(db, dias, meia_vida, dias_mapa, min_jogos, desde=""):
    agora = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    mapa, modo, mu, sy = (defaultdict(lambda: defaultdict(lambda: [0, 0])) for _ in range(4)); cont, info = defaultdict(int), {}
    for _, t, mode, mp, eid, w, l in db.execute("SELECT * FROM b"):
        idade = (agora - dt.datetime.strptime(t[:15], "%Y%m%dT%H%M%S")).total_seconds() / 86400
        if idade > dias or t[:8] < desde: continue
        if idade <= dias_mapa: cont[eid] += 1
        info[eid] = (mp, mode); pe = 0.5 ** (idade / meia_vida); w, l = json.loads(w), json.loads(l)
        for lado, outro, v in ((w, l, 1), (l, w, 0)):
            for b in lado:
                for d in (mapa[eid][b], modo[mode][b]): d[0] += pe * v; d[1] += pe
                for e in outro: x = mu[b][e]; x[0] += pe * v; x[1] += pe
                for c in lado:
                    if c != b: x = sy[b][c]; x[0] += pe * v; x[1] += pe
    rk = sorted(({"id": e, "n": info[e][0], "m": info[e][1]} for e, c in cont.items() if c >= min_jogos), key=lambda x: (x["m"], x["n"]))
    ok = {x["id"] for x in rk}; r = lambda d, mn, f=lambda k: True: {k: {j: [round(a, 1), round(g, 1)] for j, (a, g) in v.items() if g >= mn} for k, v in d.items() if f(k)}
    return dict(rk=rk, mapa=r(mapa, 1, lambda k: k in ok), modo=r(modo, 1), mu=r(mu, 4), sy=r(sy, 4))

def demo():
    nomes = "Shelly Colt Nita Bull Brock Piper Mandy Lou Gale Emz Mortis Chester Hank Chuck Bibi Rosa Edgar Surge Bolt Nani Max Gene Belle Spike".split()
    random.seed(1); f = {i: random.uniform(-.02, .02) for i in range(24)}
    rk = [{"id": 15000000 + i, "n": n, "m": m} for i, (n, m) in enumerate([("Double Swoosh", "knockout"), ("Belle's Rock", "knockout"), ("Pinhole Punt", "brawlBall"), ("Hard Rock Mine", "gemGrab")])]
    cnt = lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])); mapa, mu, sy = cnt(), cnt(), cnt()
    for _ in range(8000):
        m = random.choice(rk)["id"]; a, b = random.sample(range(24), 3), random.sample(range(24), 3)  # indices
        v = random.random() < .5 + sum(f[x] for x in a) - sum(f[x] for x in b)
        for lado, outro, ok in ((a, b, v), (b, a, not v)):
            for x in lado:
                X = 16000000 + x; q = mapa[m][X]; q[0] += ok; q[1] += 1
                for e in outro: q = mu[X][16000000 + e]; q[0] += ok; q[1] += 1
                for c in lado:
                    if c != x: q = sy[X][16000000 + c]; q[0] += ok; q[1] += 1
    return dict(demo=True, rk=rk, brawlers={16000000 + i: n for i, n in enumerate(nomes)}, mapa=mapa, modo={}, mu=mu, sy=sy)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--demo", action="store_true"); ap.add_argument("--debug", action="store_true")
    ap.add_argument("--paises", default="global,BR"); ap.add_argument("--jogadores", type=int, default=200); ap.add_argument("--extra", type=int, default=1500)
    ap.add_argument("--dias", type=int, default=14); ap.add_argument("--meia-vida", type=float, default=5)
    ap.add_argument("--dias-mapa", type=int, default=10); ap.add_argument("--min-jogos", type=int, default=30); ap.add_argument("--desde", default="", help="AAAA-MM-DD: ignora partidas anteriores (use a data do patch de balanceamento)")
    a = ap.parse_args()
    if a.demo: dados = demo()
    else:
        if not KEY: sys.exit("Defina BS_KEY (chave em developer.brawlstars.com).")
        brs = get("/brawlers")
        if not brs: sys.exit("Nao consegui acessar a API (veja a linha ERRO acima). Confira o segredo BS_KEY e se o IP da chave e 45.79.218.79.")
        db = sqlite3.connect("batalhas.db"); db.execute("CREATE TABLE IF NOT EXISTS b(k TEXT PRIMARY KEY,t,mode,map,eid,w,l)")
        coletar(db, a.paises.split(","), a.jogadores, a.extra, a.debug)
        dados = agregar(db, a.dias, a.meia_vida, a.dias_mapa, a.min_jogos, a.desde.replace("-", ""))
        dados["brawlers"] = {x["id"]: x["name"].title() for x in brs.get("items", [])}
        if not dados["rk"] or not dados["brawlers"]: sys.exit("Sem mapas do Ranked ou brawlers: rode com --debug e ajuste TIPOS/--min-jogos. dados.json mantido.")
    dados["atualizado"] = time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime())
    open("dados.json", "w", encoding="utf-8").write(json.dumps(dados))
    print("dados.json:", len(dados["rk"]), "mapas do Ranked,", len(dados["brawlers"]), "brawlers")
    if os.path.exists("index.html"):  # arquivo unico, com os dados embutidos: abre direto no celular, sem hospedagem
        t = open("index.html", encoding="utf-8").read(); k = "<script>\nconst $="
        if k in t: open("draft.html", "w", encoding="utf-8").write(t.replace(k, "<script>window.DADOS=" + json.dumps(dados).replace("</", "<\\/") + ";</script>\n" + k, 1)); print("draft.html gerado (envie este arquivo para o celular)")
