"""Seriály pro appku: stáhne známý seriály z TMDB do series.json (stejnej formát řádků jako films.json).
id seriálu = 10 000 000 + TMDB id (aby se nepletly s filmama).
Řádek: [id, název, původní název, rok, první díl, délka dílu, hodnocení, počet hodnocení, žánry, herci, tvůrci,
        streamingy, půjčovna, popis, 0, plakát, jazyk, 0, počet sérií, stav (e = dokončenej, r = pokračuje)]"""
import json, os, sys, time, datetime
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from update import get, trim

OFF = 10_000_000
# TV žánry TMDB -> pozice v masce filmů (stejný pořadí jako GT v update.py)
TV = {10759: [0, 1], 16: [2], 35: [3], 80: [4], 99: [5], 18: [6], 10751: [7], 10762: [7], 9648: [12], 10765: [14, 8], 10768: [16], 37: [17]}
SKIP = {10763, 10764, 10766, 10767}  # zprávy, reality show, telenovely, talk show
MIN = int(os.environ.get("TV_MIN_VOTES", "80"))


def main():
    t0 = time.time()
    films = json.load(open("films.json", encoding="utf-8")) if os.path.exists("films.json") else {"prov": []}
    by_name = {n: pid for pid, n in films.get("prov", [])}
    prov = (get("/watch/providers/tv", watch_region="CZ", language="cs-CZ") or {}).get("results", [])
    rename = {"Disney Plus": "Disney+", "Amazon Prime Video": "Prime Video", "Lepsi TV": "Lepší.TV", "Sky Showtime": "SkyShowtime"}
    def norm(n):
        n = n.replace(" Amazon Channel", "").replace(" Apple TV Channel", "").strip()
        return rename.get(n, n)
    pmap = {p["provider_id"]: by_name.get(norm(p["provider_name"])) for p in prov}

    base = {}
    def disc(**params):
        pg, tp = 1, 1
        while pg <= tp:
            d = get("/discover/tv", language="cs-CZ", sort_by="vote_count.desc", page=pg, **params)
            if not d:
                break
            tp = min(d["total_pages"], 500)
            for x in d["results"]:
                base.setdefault(x["id"], x)
            pg += 1
    disc(**{"vote_count.gte": MIN})
    for lang in ("cs", "sk"):
        disc(with_original_language=lang, **{"vote_count.gte": 3})
    print(len(base), "seriálů v seznamu", round(time.time() - t0), "s", flush=True)

    def detail(i):
        d = get(f"/tv/{i}", language="cs-CZ", append_to_response="aggregate_credits,watch/providers")
        if d and not d.get("overview"):
            for lang in ("sk-SK", "en-US"):
                e = get(f"/tv/{i}", language=lang)
                if e and e.get("overview"):
                    d["overview"] = e["overview"]
                    break
        return i, d
    det = {}
    with ThreadPoolExecutor(16) as ex:
        for i, d in ex.map(detail, list(base)):
            det[i] = d

    rows = []
    for i, b in base.items():
        d = det.get(i) or {}
        fd = b.get("first_air_date") or d.get("first_air_date") or ""
        gids = b.get("genre_ids") or [x["id"] for x in d.get("genres", [])]
        if not fd or any(x in SKIP for x in gids):
            continue
        g = 0
        for x in gids:
            for pos in TV.get(x, []):
                g |= 1 << pos
        if not g:
            continue
        cz = (d.get("watch/providers") or {}).get("results", {}).get("CZ", {})
        pv = sorted({pmap.get(p["provider_id"]) for p in cz.get("flatrate", [])} - {None})
        rb = 1 if (cz.get("rent") or cz.get("buy")) else 0
        cast = "|".join(c["name"] for c in (d.get("aggregate_credits") or {}).get("cast", [])[:6])
        cr = "|".join(c["name"] for c in d.get("created_by", [])[:2])
        rt = (d.get("episode_run_time") or [0])[0] or ((d.get("last_episode_to_air") or {}).get("runtime") or 0)
        t = b.get("name") or d.get("name") or ""
        ot = b.get("original_name") or ""
        st = "e" if d.get("status") in ("Ended", "Canceled") else "r"
        rows.append([OFF + i, t, ot if ot != t else "", int(fd[:4]), fd, rt, round(b.get("vote_average", 0), 1), b.get("vote_count", 0), g,
                     cast, cr, ",".join(map(str, pv)), rb,
                     trim(d.get("overview") or b.get("overview"), 210) if (b.get("vote_count", 0) >= 150 or b.get("original_language") in ("cs", "sk")) else "",
                     0, b.get("poster_path") or "", b.get("original_language") or "", 0, d.get("number_of_seasons") or 0, st])
    rows.sort(key=lambda r: -r[7])
    if len(rows) < 500:
        raise SystemExit(f"Jen {len(rows)} seriálů, nepřepisuju data")
    with open("series.json", "w", encoding="utf-8") as f:
        json.dump({"built": datetime.datetime.utcnow().isoformat(timespec="minutes") + "Z", "rows": rows}, f, ensure_ascii=False, separators=(",", ":"))
    print(len(rows), "seriálů, hotovo za", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
