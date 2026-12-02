"""Český dabing a titulky na Netflixu (Česko) přes Streaming Availability API.

Bezplatnej klíč má 1000 dotazů měsíčně, takže katalog procházíme postupně:
každej den max. DAILY stránek (20 filmů na stránku), pozice se pamatuje v dub.json.
Když dojdeme na konec, začne se znova od začátku (tím se data obnovujou).
Výstup dub.json: {"cur": kurzor, "round": n, "a": {tmdbId: [audio]}, "s": {tmdbId: [titulky]}}
"""
import json, os, re, sys, time, urllib.parse, urllib.request

KEY = os.environ.get("MOTN_KEY", "").strip()
DAILY = int(os.environ.get("DUB_DAILY", "26"))  # + 4 dotazy na top 10 = do 1000 měsíčně
P = "dub.json"
data = {"cur": "", "round": 0, "a": {}, "s": {}, "seen": {}}
if os.path.exists(P):
    try:
        data.update(json.load(open(P)))
    except Exception:
        pass
if not KEY:
    print("MOTN_KEY chybí, přeskakuju")
    json.dump(data, open(P, "w"))
    sys.exit(0)

def call(cursor):
    q = {"country": "cz", "catalogs": "netflix", "show_type": "movie", "order_by": "popularity_alltime", "output_language": "en"}
    if cursor:
        q["cursor"] = cursor
    url = "https://api.movieofthenight.com/v4/shows/search/filters?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(url, headers={"X-API-Key": KEY, "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=40).read())

def take(sh):
    tid = str(sh.get("tmdbId", "")).split("/")[-1]
    if not tid:
        return
    au, su = set(), set()
    for o in (sh.get("streamingOptions") or {}).get("cz", []):
        if (o.get("service") or {}).get("id") != "netflix":
            continue
        m = re.search(r"title/(\d+)", o.get("link") or "")
        if m:
            data.setdefault("l", {})[tid] = int(m.group(1))
        au |= {a.get("language") for a in o.get("audios", [])}
        su |= {(s.get("locale") or {}).get("language") for s in o.get("subtitles", [])}
    if not au and not su:
        return
    data["a"][tid] = sorted(x for x in au if x)
    data["s"][tid] = sorted(x for x in su if x)
    data["seen"][tid] = int(time.time() // 86400)

def changes(kind):
    q = {"country": "cz", "catalogs": "netflix", "change_type": kind, "item_type": "show", "show_type": "movie",
         "from": int(time.time()) - 4 * 86400, "output_language": "en"}
    url = "https://api.movieofthenight.com/v4/changes?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(url, headers={"X-API-Key": KEY, "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=40).read())

n = 0
# 1) co na Netflixu za poslední dny přibylo a co zmizelo (Netflix mění nabídku)
for kind in ("new", "removed"):
    try:
        d = changes(kind); n += 1
        shows = d.get("shows") or {}
        for ch in d.get("changes", []):
            sh = shows.get(ch.get("showId")) or {}
            tid = str(sh.get("tmdbId", "")).split("/")[-1]
            if not tid:
                continue
            if kind == "new":
                take(sh)
            else:
                data["a"].pop(tid, None); data["s"].pop(tid, None); data["seen"].pop(tid, None); data.get("l", {}).pop(tid, None)
        print(kind, len(d.get("changes", [])))
    except Exception as e:
        print("changes chyba:", e)
# 2) oficiální top 10 v Česku (co se zrovna nejvíc kouká)
data["top"] = data.get("top", {})
for svc in ("netflix", "hbo", "disney", "canalplus"):
    try:
        q = {"country": "cz", "service": svc, "show_type": "movie", "output_language": "en"}
        r = urllib.request.Request("https://api.movieofthenight.com/v4/shows/top?" + urllib.parse.urlencode(q), headers={"X-API-Key": KEY, "Accept": "application/json"})
        arr = json.loads(urllib.request.urlopen(r, timeout=40).read())
        n += 1
        ids = [str(x.get("tmdbId", "")).split("/")[-1] for x in arr]
        data["top"][svc] = [int(i) for i in ids if i.isdigit()][:10]
        for x in arr:
            take(x)
        print("top", svc, len(data["top"][svc]))
    except Exception as e:
        print("top chyba", svc, e)
# 3) postupně celej katalog, nejznámější filmy první
while n < DAILY:
    try:
        d = call(data.get("cur") or "")
    except Exception as e:
        print("chyba:", e)
        break
    n += 1
    before = len(data["a"])
    for sh in d.get("shows", []):
        take(sh)
    print("stránka:", len(d.get("shows", [])), "filmů, nových", len(data["a"]) - before)
    if d.get("hasMore"):
        data["cur"] = d.get("nextCursor", "")
    else:
        data["cur"] = ""
        data["round"] = data.get("round", 0) + 1
        # co nebylo vidět 45 dní, už na Netflixu není
        today = int(time.time() // 86400)
        for k in [k for k, v in data["seen"].items() if today - v > 45]:
            data["a"].pop(k, None); data["s"].pop(k, None); data["seen"].pop(k, None)
        break
cz = sum(1 for v in data["a"].values() if "ces" in v)
print(f"{n} dotazů, známe {len(data['a'])} filmů z Netflixu, s českým dabingem {cz}")
json.dump(data, open(P, "w"))
