"""Stáhne aktuální filmy z TMDB a uloží films.json pro appku Filip a Verča filmy.
Spouští ho GitHub Action každý den (viz .github/workflows/update.yml)."""
import json, os, sys, time, datetime, collections, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

KEY = os.environ.get("TMDB_KEY") or sys.exit("chybí TMDB_KEY")
API = "https://api.themoviedb.org/3"
GT = [28, 12, 16, 35, 80, 99, 18, 10751, 14, 36, 27, 10402, 9648, 10749, 878, 53, 10752, 37]
MIN_VOTES = int(os.environ.get("MIN_VOTES", "35"))
OUT = os.environ.get("OUT", "films.json")


def get(path, **params):
    params["api_key"] = KEY
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def trim(s, n=210):
    s = (s or "").strip().replace("\n", " ")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def main():
    t0 = time.time()
    prov = (get("/watch/providers/movie", watch_region="CZ", language="cs-CZ") or {}).get("results", [])
    pname = {p["provider_id"]: p["provider_name"] for p in prov}

    base, np = {}, []
    page = 1
    while True:
        d = get("/movie/now_playing", region="CZ", language="cs-CZ", page=page)
        if not d:
            break
        for x in d["results"]:
            base[x["id"]] = x
            np.append(x["id"])
        if page >= d["total_pages"]:
            break
        page += 1

    def year(y):
        out, pg, tp = [], 1, 1
        while pg <= tp:
            d = get("/discover/movie", language="cs-CZ", sort_by="vote_count.desc", **{"vote_count.gte": MIN_VOTES,
                    "primary_release_date.gte": f"{y}-01-01", "primary_release_date.lte": f"{y}-12-31"}, page=pg)
            if not d:
                break
            tp = min(d["total_pages"], 500)
            out += d["results"]
            pg += 1
        return out

    this_year = datetime.date.today().year
    with ThreadPoolExecutor(8) as ex:
        for res in ex.map(year, range(this_year + 1, 1914, -1)):
            for x in res:
                base.setdefault(x["id"], x)
    # české a slovenské filmy: mají málo hodnocení, tak pro ně nižší laťka
    def disc(**params):
        out, pg, tp = [], 1, 1
        while pg <= tp:
            d = get("/discover/movie", language="cs-CZ", sort_by="vote_count.desc", page=pg, **params)
            if not d:
                break
            tp = min(d["total_pages"], 500)
            out += d["results"]
            pg += 1
        return out
    n0 = len(base)
    for lang in ("cs", "sk"):
        for x in disc(with_original_language=lang, **{"vote_count.gte": 3}):
            base.setdefault(x["id"], x)
    for x in disc(with_origin_country="CZ", **{"vote_count.gte": 3}):
        base.setdefault(x["id"], x)
    print(len(base) - n0, "českých/slovenských navíc", flush=True)
    # všechno, co jde v ČR na streamingu (i méně známý filmy)
    n0 = len(base)
    ids = "|".join(str(k) for k, v in pname.items() if v in ("Netflix", "HBO Max", "Max", "Disney Plus", "Amazon Prime Video", "SkyShowtime", "Oneplay", "Prima Plus", "Canal+", "Lepsi TV", "Lepší.TV"))
    if ids:
        for x in disc(watch_region="CZ", with_watch_providers=ids, with_watch_monetization_types="flatrate", **{"vote_count.gte": 10}):
            base.setdefault(x["id"], x)
    print(len(base) - n0, "ze streamingu navíc", flush=True)
    print(len(base), "filmů v seznamu", round(time.time() - t0), "s", flush=True)

    def detail(i):
        d = get(f"/movie/{i}", language="cs-CZ", append_to_response="credits,watch/providers")
        if d and not d.get("overview"):
            for lang in ("sk-SK", "en-US"):  # radši slovensky než anglicky
                e = get(f"/movie/{i}", language=lang)
                if e and e.get("overview"):
                    d["overview"] = e["overview"]
                    break
        return i, d

    det = {}
    with ThreadPoolExecutor(16) as ex:
        for n, (i, d) in enumerate(ex.map(detail, list(base))):
            det[i] = d
            if n % 2000 == 0:
                print(n, "detailů", round(time.time() - t0), "s", flush=True)

    # sloučení kanálů (Amazon/Apple Channel) na hlavní službu
    alias = {}
    for pid, nm in pname.items():
        if "Channel" in nm:
            root = nm.replace(" Amazon Channel", "").replace(" Apple TV Channel", "").replace("Sky Showtime", "SkyShowtime").strip()
            tgt = [q for q, n2 in pname.items() if n2 == root]
            if tgt:
                alias[pid] = tgt[0]
    rename = {"Disney Plus": "Disney+", "Amazon Prime Video": "Prime Video", "Lepsi TV": "Lepší.TV"}
    order = ["Netflix", "HBO Max", "Disney+", "Prime Video", "SkyShowtime", "Oneplay", "Prima Plus", "Canal+", "Lepší.TV", "MUBI", "Artiflix"]
    pname = {k: rename.get(v, v) for k, v in pname.items()}
    keep_ids = {k for k, v in pname.items() if v in order}

    rows = []
    for i, b in base.items():
        d = det.get(i) or {}
        rd = b.get("release_date") or d.get("release_date") or ""
        if not rd:
            continue
        g = 0
        for x in b.get("genre_ids") or [x["id"] for x in d.get("genres", [])]:
            if x in GT:
                g |= 1 << GT.index(x)
        if not g:
            continue
        cz = (d.get("watch/providers") or {}).get("results", {}).get("CZ", {})
        pv = sorted({alias.get(p["provider_id"], p["provider_id"]) for p in cz.get("flatrate", [])} & keep_ids)
        rb = 1 if (cz.get("rent") or cz.get("buy")) else 0
        cast = "|".join(c["name"] for c in (d.get("credits") or {}).get("cast", [])[:6])
        dr = "|".join([c["name"] for c in (d.get("credits") or {}).get("crew", []) if c.get("job") == "Director"][:2])
        t = b.get("title") or d.get("title") or ""
        ot = b.get("original_title") or ""
        rows.append([i, t, ot if ot != t else "", int(rd[:4]), rd, d.get("runtime") or 0, round(b.get("vote_average", 0), 1),
                     b.get("vote_count", 0), g, cast, dr, ",".join(map(str, pv)), rb, (trim(d.get("overview") or b.get("overview"), 210) if (b.get("vote_count", 0) >= 300 or (b.get("original_language") in ("cs", "sk"))) else ""),  # méně známý: popis se načte až v detailu (menší soubor = rychlejší appka)
                     1 if i in np else 0, b.get("poster_path") or "", b.get("original_language") or "",
                     ((d.get("belongs_to_collection") or {}).get("id") or 0)])  # série (např. Harry Potter)
    rows.sort(key=lambda r: -r[7])
    prov_list = [[k, n] for n in order for k, v in pname.items() if v == n and k in keep_ids]
    if len(rows) < 3000:  # něco se pokazilo (TMDB nejede?) – radši nechat včerejší data
        raise SystemExit(f"Jen {len(rows)} filmů, nepřepisuju data")
    out = {"built": datetime.datetime.utcnow().isoformat(timespec="minutes") + "Z", "prov": prov_list, "rows": rows}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(len(rows), "filmů,", sum(r[14] for r in rows), "v kinech, hotovo za", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
