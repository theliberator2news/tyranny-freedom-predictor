"""Daily update. Pulls each free public source, checks it, scores every country, and only then publishes.

Design rule: a broken, missing or strange source can never break the site. Each source is fetched and checked on
its own. If anything looks wrong, that source keeps its last good copy and the page shows the date it is from.
"""
import io, json, math, os, re, shutil, sys, tempfile, time, urllib.parse, urllib.request, zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from spec import *
import solutions as sol, extras

ROOT = Path(os.environ.get("PREDICTOR_ROOT", Path(__file__).resolve().parents[1]))
DATA, STATE = ROOT / "data", ROOT / "data" / "state"
UA = {"User-Agent": "tyranny-freedom-predictor/1.0 (open-source research site on GitHub Pages)"}
UCDP = "https://ucdp.uu.se/downloads/"
OWID = "https://ourworldindata.org/grapher/{}.csv?v=1&csvType=full&useColumnShortNames=true"
VDEM = "https://raw.githubusercontent.com/vdeminstitute/vdemdata/master/"
GDELT = "http://data.gdeltproject.org/events/{:%Y%m%d}.export.CSV.zip"
NOW = datetime.now(timezone.utc)
PER_MONTH = 1200              # UCDP recorded 1,100 to 2,400 events a month since 2019; far fewer means a damaged file
FORMAT = 5                    # raise this when the scoring method changes, so a new method is never logged as a change in the world
PAST = 10                     # the direction gauge compares today with this many years earlier
STEADY = dict(world=1, country=2)      # moves smaller than this many points are called "about the same"
MINDS = ["no_more_respect", "no_obey_rulers", "no_child_obedience", "no_strongman"]             # four survey answers that reject authority

class Reject(Exception): "Source answered, but the content failed a check."

def get(url, tries=3, timeout=180):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r: return r.read()
        except Exception as e:
            if i == tries - 1 or getattr(e, "code", 0) in (403, 404, 410): raise
            time.sleep(4 * (i + 1))

def need(ok, why):
    if not ok: raise Reject(why)

def save(df, name): tmp = STATE / (name + ".tmp"); df.to_csv(tmp, index=False); tmp.replace(STATE / name)
def read(name): return pd.read_csv(STATE / name, keep_default_na=False, na_values=[""])
def write_json(p, o, **k): t = p.with_suffix(p.suffix + ".tmp"); t.write_text(json.dumps(o, **k)); t.replace(p)

# ---------------------------------------------------------------- sources
def src_ucdp_final(man):
    """Yearly verified record of every known deadly event since 1989 (about 40 MB, only fetched when a new version appears)."""
    page = get(UCDP).decode("utf-8", "ignore"); vs = sorted({int(x) for x in re.findall(r"ged(\d{3})-csv\.zip", page)})
    need(vs, "no GED link on the download page"); new = vs[-1]
    if str(new) == str(man.get("version")): return None
    z = zipfile.ZipFile(io.BytesIO(get(f"{UCDP}ged/ged{new}-csv.zip", timeout=600)))
    g = read_ged(z.open([n for n in z.namelist() if n.lower().endswith(".csv")][0]), war_names())
    end = int(g.year.max()); need(len(g) > 300_000 and end >= 2024 and g.country_id.nunique() > 90, f"unexpected size {len(g)}/{end}")
    s = state_killings(g); need(s.best.sum() > 800_000, "state killings total too low")
    w = war_deaths(g); need(w.whole.sum() > 1_800_000 and w.gw.nunique() > 90, "war deaths total too low"); w = w.groupby(["gw", "m"])[["best", "low", "high", "whole"]].sum().round(2).reset_index(); save(w[(w.best > 0) | (w.high > 0)], "war_deaths.csv"); write_json(STATE / "government_names.json", dict(sorted({**war_names(), **government_names(g)}.items())), indent=0)
    save(s.groupby(["gw", "m"])[["best", "whole"]].sum().round(2).reset_index(), "state_killings.csv"); save(g.groupby(["country_id", "m"]).best.sum().reset_index(), "conflict_deaths.csv")
    write_json(STATE / "known_dyads.json", sorted(int(x) for x in g.dyad_new_id.unique()))
    if (STATE / "recent_events.csv").exists(): e = read("recent_events.csv"); save(e[e.m > month(end, 12)], "recent_events.csv")   # now superseded
    return dict(version=str(new), covers=f"1989-{end}", end_month=month(end, 12), war_end=month(end, 12), per_month=round(float((g.year == end).sum() / 12)))

def war_names(): p = STATE / "government_names.json"; return json.loads(p.read_text()) if p.exists() else {}

def src_ucdp_wars(man):
    """Yearly list of every armed conflict and the governments that fought in it or sent troops."""
    page = get(UCDP).decode("utf-8", "ignore"); f = {int(v): u for u, v in re.findall(r"""href=["']([^"']*ucdp-prio-acd-(\d{3})-csv\.zip)""", page)}; need(f, "no conflict list on the download page"); new = max(f)
    if str(new) == str(man.get("version")): return None
    z = zipfile.ZipFile(io.BytesIO(get(urllib.parse.urljoin(UCDP, f[new])))); w = read_wars(z.open([n for n in z.namelist() if n.lower().endswith(".csv")][0])); end = int(w.year.max())
    need(end >= 2024 and w.year.min() == 1946 and len(w) > 5500 and w[w.year == end].conflict.nunique() >= 25, f"unexpected size {len(w)}/{end}"); save(w, "wars.csv"); return dict(version=str(new), covers=f"1946-{end}")

def candidate_months(name):
    p = [int(t) for t in re.findall(r"\d+", name.replace(".csv", ""))]           # v26_0_11 -> month 11;  v26_01_26_09 -> Jan..Sep
    if len(p) == 3 and p[1] == 0 and 1 <= p[2] <= 12: return [month(2000 + p[0], p[2])], 0
    if len(p) == 4 and p[0] == p[2] and p[1] <= p[3] <= 12: return list(range(month(2000 + p[0], p[1]), month(2000 + p[0], p[3]) + 1)), 1
    return [], 0

def src_ucdp_monthly(man):
    """Preliminary events, released around the 20th of each month. Cumulative quarterly files replace monthly ones."""
    page = get(UCDP).decode("utf-8", "ignore"); names = set(re.findall(r"GEDEvent_v\d+(?:_\d+){2,3}\.csv", page))
    need(names, "no monthly link on the download page"); done = man.get("files", {}); y = NOW.year % 100
    for k in range(1, 13): names.add(f"GEDEvent_v{y}_0_{k}.csv")                  # the page lists only the newest; older months may still be up
    old = read("recent_events.csv") if (STATE / "recent_events.csv").exists() else pd.DataFrame(columns="id m type dyad country_id gwnoa war best low high rank".split())
    got = dict(done); have = {m: r for m, r in ((int(k), v) for k, v in man.get("months", {}).items())}; changed = False
    for n in sorted(names, key=lambda n: (candidate_months(n)[1], n)):
        ms, rank = candidate_months(n)
        if not ms or n in done or max(ms) > month(NOW.year, NOW.month): continue
        if all(have.get(m, -1) >= rank for m in ms) and rank == 0: continue
        listed = n in page
        try: raw = get(UCDP + "candidateged/" + n, tries=3 if listed else 1)
        except Exception:
            if listed: raise
            continue
        g = read_ged(io.BytesIO(raw), war_names()); need(len(g) > .4 * PER_MONTH * len(ms) and {1, 2, 3} >= set(g.type_of_violence.astype(int)) and all((g.m == t).sum() > .2 * PER_MONTH for t in ms), f"{n}: too few events ({len(g)})")
        g = g[(g.code_status.astype(str).str.strip().str.lower() == "clear") & g.m.isin(ms)].drop_duplicates("id")
        e = pd.DataFrame(dict(id=g.id, m=g.m, type=g.type_of_violence.astype(int), dyad=g.dyad_new_id.astype(int), country_id=g.country_id, gwnoa=g.gwnoa, war=g.war, best=g.best, low=g.low, high=g.high, rank=rank))
        old = pd.concat([old[~old.m.isin(ms)], e]) if len(old) else e
        for m in ms: have[m] = rank
        got[n] = NOW.date().isoformat(); changed = True
    if not changed: return None
    old = old.sort_values("rank").drop_duplicates("id", keep="last"); need(old.m.nunique() >= 1, "no months"); save(old.sort_values(["m", "id"]), "recent_events.csv")
    return dict(version=label(max(have)), covers=f"to {label(max(have))}", files=got, months={str(k): v for k, v in sorted(have.items())})

def src_vdem(man):
    ver = re.search(r"^Version:\s*([\d.]+)", get(VDEM + "DESCRIPTION").decode(), re.M); need(ver, "no version line"); ver = ver.group(1)
    if ver == man.get("version"): return None
    import pyreadr
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "v.RData"; f.write_bytes(get(VDEM + "data/vdem.RData", timeout=600)); v = next(iter(pyreadr.read_r(str(f)).values()))
    need(set(VDEM_COLS) <= set(v.columns), "columns missing: " + str(set(VDEM_COLS) - set(v.columns))); save_vdem(v)
    return dict(version=ver, covers=f"to {int(v.year.max())}")

RANGES = dict(civ="v2x_civlib", rule="v2x_rule", kill="v2clkill_osp", slm="v2clslavem_osp", slf="v2clslavef_osp", own="v2clstown_osp")
def save_vdem(raw):
    v = tidy_vdem(raw); last = v[v.year == v.year.max()]
    need(len(last) >= 170 and v.year.max() >= 2025 and last["T"].between(0, 100).all() and 25 < last["T"].mean() < 60, "scores out of range")
    z = v[~v.country_text_id.isin(NOT_STATES)]; e = (100 * still(z).groupby(z.year).mean()).round(1); e.insert(0, "countries", still(z).slavery.notna().groupby(z.year).sum())
    need(e.index.min() < 1800 and len(e) > 200 and e.tail(1)[["slavery", "kings"]].max(axis=1).iloc[0] < 30, "history out of range"); save(e.reset_index(), "evolution.csv")
    s = since(z); need(len(s) > 480, "dates missing"); save(s, "since.csv")
    y = int(v.year.max()); f = freedoms(raw, (y - 5, y))
    if f.item.nunique() >= 15 and (f.groupby("item").iso.nunique() > 150).all(): save(f, "freedoms.csv")     # extra detail for the "why"; never holds up the scores
    r = raw[(raw.year.astype(int) == y)].set_index("country_text_id"); q = pd.DataFrame({k: (r[c + "_codehigh"] - r[c + "_codelow"]) / 2 for k, c in RANGES.items()}).astype(float)   # experts disagree by about this much (one standard deviation)
    save(q.round(4).rename_axis("iso").reset_index(), "vdem_ranges.csv")
    if {"e_fh_pr", "e_fh_cl"} <= set(raw.columns):
        h = fh_ratings(raw)
        if len(h) > 4500: save(h, "freedom_house_ratings.csv")
    try: save_solutions(raw, y - PAST)
    except Exception as e: print("solutions: ratings kept from last time:", type(e).__name__, e)                                                                    # extra detail; never holds up the scores
    v = v[v.year >= 1995]; num = [c for c in v.columns if c.startswith("v2") or c == "T"]; v[num] = v[num].round(4); save(v.drop(columns="COWcode"), "vdem.csv")

def save_solutions(raw, base):
    t = sol.from_vdem(raw, base); need(t.key.nunique() >= 14 and (t.groupby("key").iso.nunique() > 140).all() and t.v1.between(0, 100).all(), "solution ratings out of range"); save(t, "solutions_vdem.csv")
    m = sol.morality_ratings(raw, base); need(len(m) > 330 and m.drop(columns=["iso", "year"]).stack().dropna().between(0, 100).all(), "morality ratings out of range"); save(m, "morality.csv")

def base_year(): return int(read("vdem.csv").year.max()) - PAST

def owid(slug, col, out, lo, hi, n, since, past=False):
    d = pd.read_csv(io.BytesIO(get(OWID.format(slug)))); d.columns = [c.lower() for c in d.columns]
    val = [c for c in d.columns if c not in ("entity", "code", "year", "owid_region") and not c.endswith("original_year") and pd.api.types.is_numeric_dtype(d[c])]
    need("code" in d and "year" in d and val, "columns changed: " + ",".join(d.columns)); d = d.dropna(subset=["code", val[0]])
    oy = [c for c in d.columns if c.endswith("original_year")]
    if oy: d["year"] = d[oy[0]].fillna(d.year).astype(int)
    d = d[(d.year >= since) & (d.code.astype(str).str.len() == 3) | (d.code == "OWID_KOS")]; d["code"] = d.code.replace("OWID_KOS", "XKX")
    b = d[d.year == base_year()]
    if past and len(b) >= 100: save(b[["code", val[0], "year"]].set_axis(["iso", col, "year"], axis=1).round(2), out.replace(".csv", "_past.csv"))             # ten years earlier, for the direction gauge
    d = d.sort_values("year").drop_duplicates("code", keep="last"); need(len(d) >= n and d[val[0]].between(lo, hi).all(), f"{len(d)} countries, range {d[val[0]].min()}-{d[val[0]].max()}")
    return merge(out, pd.DataFrame({"iso": d.code, col: d[val[0]].round(3), "year": d.year}))

def merge(out, new):
    """Newest year wins, and a country we already had is never lost."""
    allr = pd.concat([read(out), new]) if (STATE / out).exists() else new
    allr = allr.sort_values("year", kind="stable").drop_duplicates("iso", keep="last").sort_values("iso")
    if (STATE / out).exists() and allr.reset_index(drop=True).round(2).equals(read(out).reset_index(drop=True).round(2)): return None
    save(allr, out); y = int(new.year.max()); return dict(version=str(y), covers=f"to {y}")

def worldbank(ind, col, out, lo, hi, n):
    j = json.loads(get(f"https://api.worldbank.org/v2/country/all/indicator/{ind}?format=json&mrnev=1&per_page=1000"))
    need(isinstance(j, list) and len(j) == 2 and j[1] and int(j[0].get("pages", 1)) == 1, "layout changed")
    new = pd.DataFrame([(r["countryiso3code"], round(float(r["value"]), 2), int(r["date"])) for r in j[1] if r.get("value") is not None and len(r.get("countryiso3code") or "") == 3], columns=["iso", col, "year"])
    need(len(new) >= n and new[col].between(lo, hi).all(), f"{len(new)} rows"); return merge(out, new)

def src_births(man): return worldbank("SP.REG.BRTH.ZS", "births_registered", "births.csv", 0, 100, 150)
def src_schooling(man): return worldbank("SE.COM.DURS", "compulsory_years", "schooling.csv", 0, 20, 150)
def src_spending(man):
    k, y = "G_X_G01_GDP_PT", NOW.year - 1; j = json.loads(get(f"https://www.imf.org/external/datamapper/api/v1/{k}?periods={base_year()},{y}"))["values"][k]      # last finished year, and the year the gauge starts from
    table = lambda y: pd.DataFrame([({"UVK": "XKX"}.get(i, i), round(float(v[str(y)]), 2), y) for i, v in j.items() if len(i) == 3 and v.get(str(y)) is not None], columns=["iso", "spending", "year"])
    new, before = table(y), table(base_year())
    if len(before) >= 150: save(before, "spending_past.csv")
    need(len(new) >= 150 and new.spending.between(0, 250).all() and 20 < new.spending.median() < 45, f"{len(new)} rows"); return merge("spending.csv", new)
def src_tax(man): return owid("tax-revenues-as-a-share-of-gdp-unu-wider", "tax", "tax.csv", 0, 75, 150, 2010, past=True)
def src_population(man): return owid("population", "population", "population.csv", 500, 2e9, 200, 2015)

def src_freedom_house(man):
    """Freedom House's 0-100 score for every country and year. It rates freedom with its own analysts, so it is an independent check on V-Dem."""
    d = pd.read_csv(io.BytesIO(get(OWID.format("freedom-score-fh")))); d.columns = [c.lower() for c in d.columns]; val = [c for c in d.columns if c not in ("entity", "code", "year", "owid_region") and pd.api.types.is_numeric_dtype(d[c])]
    need("code" in d and "year" in d and val, "columns changed: " + ",".join(d.columns)); d["code"] = d.code.replace("OWID_KOS", "XKX"); d = d[(d.code.astype(str).str.len() == 3) & d[val[0]].notna()]; end = int(d.year.max())
    need((d[d.year == end].code.nunique() >= 180) and d[val[0]].between(-10, 100).all() and 45 < d[d.year == end][val[0]].mean() < 70, f"{len(d)} rows to {end}")
    n = pd.DataFrame(dict(iso=d.code, year=d.year.astype(int), score=d[val[0]].clip(0, 100).astype(float))).drop_duplicates(["iso", "year"], keep="last"); o = read("freedom_house.csv"); j = n.merge(o, on=["iso", "year"]); need(len(j) < 500 or (j.score_x - j.score_y).abs().mean() < 2, "old scores changed")
    a = pd.concat([o, n]).drop_duplicates(["iso", "year"], keep="last").sort_values(["iso", "year"]).reset_index(drop=True)
    if a.astype(o.dtypes.to_dict()).equals(o.sort_values(["iso", "year"]).reset_index(drop=True)): return None
    save(a, "freedom_house.csv"); return dict(version=str(end), covers=f"to {end}")

def freedom_house(ix, years):
    """Score per country and year. Years before the 0-100 scores begin use the older 1-7 ratings, turned into points with Freedom House's own table. A gap takes the last known year."""
    a, b = read("freedom_house_ratings.csv").rename(columns={"points": "score"}), read("freedom_house.csv"); t = pd.concat([a, b]).drop_duplicates(["iso", "year"], keep="last").pivot(index="iso", columns="year", values="score")
    t = t.reindex(columns=range(int(t.columns.min()), max(int(t.columns.max()), max(years)) + 1)).ffill(axis=1, limit=2); return t.reindex(ix)[list(years)]

def src_trust(man): return owid("self-reported-trust-attitudes", "trust", "trust.csv", 0, 100, 80, 2010)

def src_everyday(man):
    """Money, food, military, tobacco and farm work. Each one is checked by itself, so one bad series cannot spoil the others."""
    f = "solutions_worldbank.csv"; old = read(f) if (STATE / f).exists() else pd.DataFrame(columns=sol.COLS); t, bad, b, real = old, [], base_year(), set(read("population.csv").iso) | {"WLD"}
    for key, (ind, lo, hi, n) in sol.WB.items():
        try:
            j = json.loads(get(f"https://api.worldbank.org/v2/country/all/indicator/{ind}?format=json&date={b - PAST}:{NOW.year}&per_page=20000"))
            need(isinstance(j, list) and len(j) == 2 and j[1] and int(j[0].get("pages", 1)) == 1, "layout changed")
            d = pd.DataFrame([(r["countryiso3code"], int(r["date"]), float(r["value"])) for r in j[1] if r.get("value") is not None and len(r.get("countryiso3code") or "") == 3], columns=["iso", "year", "value"])
            need(d.value.between(lo, hi).all(), "values out of range"); new = sol.from_worldbank(key, d[d.iso.isin(real)], b, PAST, NOW.year); o = old[old.key == key]; both = new.merge(o, on="iso")
            need(len(new) >= n and (len(both) < 50 or abs((both.v1_x - both.v1_y).median()) < 10), f"{len(new)} countries, or a jump too big to believe")
            t = pd.concat([t[t.key != key], o[~o.iso.isin(new.iso)], new])                  # a country we already had is never lost
        except Exception as e: bad.append(f"{key} ({type(e).__name__}: {str(e)[:60]})")
    t = t.sort_values(["key", "iso"]).reset_index(drop=True); same = len(old) and t.round(2).equals(old.sort_values(["key", "iso"]).reset_index(drop=True).round(2).astype(t.dtypes.to_dict()))
    if not same and len(t): save(t, f)
    need(not bad and len(t), "kept the last copy of " + ", ".join(bad)); return None if same else dict(version=str(int(t.y1.max())), covers=f"to {int(t.y1.max())}")

def src_defi(man):
    """Money held in decentralized finance: 1 January of each year, and the newest day."""
    d = pd.DataFrame(json.loads(get("https://api.llama.fi/v2/historicalChainTvl"))); need({"date", "tvl"} <= set(d) and len(d) > 2500, "layout changed")
    d["day"] = pd.to_datetime(d.date.astype(int), unit="s").dt.strftime("%Y-%m-%d"); d = d.sort_values("day"); last = d.iloc[-1]
    need((NOW.date() - date.fromisoformat(last.day)).days <= 7 and 1e9 < last.tvl < 1e13, f"{last.day}: {last.tvl}")
    d = d[(d.day.str.endswith("-01-01") & (d.day >= "2019")) | (d.day == last.day)]; save(pd.DataFrame(dict(day=d.day, usd=d.tvl.astype("int64"))), "defi.csv"); return dict(version=last.day, covers="to " + last.day)

WORDS = ["voluntaryism", "statism", "anarcho-capitalism"]
def src_words(man):
    """How often English books use the words, from Google Books. New books are added every few years, so once a month is enough."""
    if man.get("fetched") and (NOW.date() - date.fromisoformat(man["fetched"])).days < 30: return None
    j = json.loads(get("https://books.google.com/ngrams/json?content=" + urllib.parse.quote(",".join(WORDS)) + f"&year_start=1800&year_end={NOW.year}&corpus=en&smoothing=4")); got = {str(q["ngram"]).replace(" - ", "-").lower(): q["timeseries"] for q in j}
    need(set(WORDS) <= set(got) and all(len(got[w]) > 200 and 0 <= min(got[w]) and max(got[w]) < 1e-5 for w in WORDS), "layout changed"); n = len(got[WORDS[0]]); end = 1800 + n - 1; need(end <= NOW.year and got["statism"][-1] > 0, f"ends in {end}")
    save(pd.DataFrame([(w, 1800 + k, round(1e9 * v, 3)) for w in WORDS for k, v in enumerate(got[w]) if k % 2 == (n - 1) % 2], columns=["word", "year", "per_billion"]), "words.csv"); return dict(version=str(end), covers=f"to {end}", fetched=NOW.date().isoformat())

def src_views(man):
    """How many times people opened the Wikipedia page on voluntaryism each month."""
    last = NOW.year * 12 + NOW.month - 2; end = f"{last // 12}-{last % 12 + 1:02d}"
    if man.get("version") == end: return None
    j = json.loads(get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/Voluntaryism/monthly/2015070100/{NOW.year}{NOW.month:02d}0100"))["items"]
    d = pd.DataFrame([(q["timestamp"][:4] + "-" + q["timestamp"][4:6], int(q["views"])) for q in j], columns=["month", "views"]).drop_duplicates("month").sort_values("month"); d = d[d.month <= end]
    need(len(d) > 60 and d.views.gt(0).all(), f"{len(d)} months"); save(d, "views.csv"); return dict(version=d.month.iloc[-1], covers="to " + d.month.iloc[-1])

def fips():
    c = read("fips_iso.csv"); return dict(zip(c.fips, c.iso))

def src_news(man):
    """Daily count of machine-read news reports (GDELT). Shown as a pulse only, never used in the scores."""
    f = STATE / "news_daily.csv"; old = pd.read_csv(f, keep_default_na=False) if f.exists() else pd.DataFrame(columns="day iso total force coop".split())
    have, F, new = set(old.day.astype(str)), fips(), []
    for k in range(1, 36):
        day = (NOW - timedelta(days=k)).date()
        if day.isoformat() in have: continue
        try: z = zipfile.ZipFile(io.BytesIO(get(GDELT.format(day), tries=2)))
        except Exception:
            if k > 5 and not new: break                                              # source is down, do not hammer it
            continue                                                                 # the newest day is sometimes late
        raw = z.read(z.namelist()[0]); width = raw[:raw.find(b"\n")].count(b"\t") + 1; need(width == 58, f"news file layout changed ({width} columns)")
        d = pd.read_csv(io.BytesIO(raw), sep="\t", header=None, usecols=[12, 22, 28, 29, 51], dtype=str, quoting=3, keep_default_na=False, on_bad_lines="skip")
        need(len(d) > 5000 and d[28].str.fullmatch(r"\d{2}").mean() > .98, "news file content changed")
        d["iso"] = d[51].map(F); d = d[d.iso.notna()]; gov = {"GOV", "MIL", "COP", "SPY", "JUD"}
        d["force"] = d[12].isin(gov) & d[28].isin(["17", "18", "19", "20"]); d["coop"] = (d[29] == "2") & ~d[12].isin(gov) & ~d[22].isin(gov)
        a = d.groupby("iso").agg(total=("iso", "size"), force=("force", "sum"), coop=("coop", "sum")).reset_index(); a.insert(0, "day", day.isoformat()); new.append(a)
    if not new: need(len(old) and max(have) >= (NOW.date() - timedelta(days=5)).isoformat(), "no news files for the last five days"); return None
    a = pd.concat([old, *new]); a = a[a.day >= (NOW.date() - timedelta(days=36)).isoformat()]; save(a.sort_values(["day", "iso"]), "news_daily.csv")
    return dict(version=a.day.max(), covers="to " + a.day.max())

SOURCES = dict(
    ucdp_final=(src_ucdp_final, "Deliberate killings of civilians and war deaths, checked yearly records", "UCDP Georeferenced Event Dataset, Uppsala University", UCDP, "yearly, June"),
    ucdp_monthly=(src_ucdp_monthly, "The same, first monthly counts", "UCDP Candidate Events, Uppsala University", UCDP, "monthly, about the 20th"),
    ucdp_wars=(src_ucdp_wars, "Every armed conflict since 1946 and the governments that fought in it", "UCDP/PRIO Armed Conflict Dataset, Uppsala University and PRIO", UCDP, "yearly, June"),
    vdem=(src_vdem, "Experts’ ratings of repression, forced labor and government ownership, and rulers since 1789", "V-Dem Country-Year Dataset", "https://www.v-dem.net/", "yearly, March"),
    freedom_house=(src_freedom_house, "A second, independent rating of repression", "Freedom House, Freedom in the World, via Our World in Data", "https://ourworldindata.org/grapher/freedom-score-fh", "yearly, spring"),
    draft=(None, "Whether people can be forced into the military", "The World Factbook, copy of September 2026, compared with Wikipedia’s country table", "https://github.com/factbook/factbook.json", "entered by hand"),
    tax=(src_tax, "Taxes as a share of yearly economic output (GDP)", "UNU-WIDER via Our World in Data", "https://ourworldindata.org/grapher/tax-revenues-as-a-share-of-gdp-unu-wider", "yearly"),
    births=(src_births, "Births registered by the government", "World Bank and UNICEF", "https://data.worldbank.org/indicator/SP.REG.BRTH.ZS", "yearly"),
    schooling=(src_schooling, "Years of compulsory schooling", "World Bank and UNESCO", "https://data.worldbank.org/indicator/SE.COM.DURS", "yearly"),
    spending=(src_spending, "Government spending as a share of yearly economic output (GDP)", "International Monetary Fund", "https://www.imf.org/external/datamapper/G_X_G01_GDP_PT", "April and October"),
    minds=(None, "Four survey questions on obeying authority, asked in 87 countries", "European and World Values Surveys 2017-2022, GESIS tables", "https://access.gesis.org/dbk/69549", "every five years or so, entered by hand"),
    slavery=(None, "People in modern slavery per 1,000", "Walk Free Global Slavery Index 2023", "https://www.walkfree.org/global-slavery-index/", "every few years, entered by hand"),
    population=(src_population, "Population", "UN via Our World in Data", "https://ourworldindata.org/grapher/population", "yearly"),
    everyday=(src_everyday, "Consumer prices, food insecurity, military spending, tobacco use and farm work (solutions and problems), and murders and income (morality test)", "World Bank, with FAO, SIPRI, WHO, ILO and UNODC", "https://data.worldbank.org/", "yearly"),
    trust=(src_trust, "Adults who say most people can be trusted (solutions and problems)", "European and World Values Surveys via Our World in Data", "https://ourworldindata.org/grapher/self-reported-trust-attitudes", "every five years or so"),
    defi=(src_defi, "Money held in decentralized finance (solutions and problems)", "DefiLlama", "https://defillama.com/", "daily"),
    crypto=(None, "Rank in everyday cryptocurrency use, top 20 of 117 countries (solutions and problems)", "Chainalysis 2026 Global Crypto Adoption Index", "https://www.chainalysis.com/blog/2026-global-crypto-adoption-index/", "yearly, September, entered by hand"),
    homeschool=(None, "Whether homeschooling is allowed, 78 countries (solutions and problems)", "Wikipedia’s country table, compared with UNESCO’s 2025 review", "https://en.wikipedia.org/wiki/Homeschooling_international_status_and_statistics", "entered by hand"),
    organic=(None, "Share of farmland that is organic (solutions and problems)", "FiBL, via Wikipedia’s country table", "https://en.wikipedia.org/wiki/List_of_countries_by_organic_farmland", "entered by hand"),
    choice=(None, "Freedom to choose one’s life, and having someone to count on (solutions and problems)", "Gallup World Poll 2020-2022, World Happiness Report 2023", "https://www.worldhappiness.report/data-sharing/", "entered by hand"),
    covid=(None, "Days under COVID stay-at-home orders, 2020-2022 (solutions and problems)", "Oxford COVID-19 Government Response Tracker, final edition", "https://github.com/OxCGRT/covid-policy-dataset", "finished"),
    words=(src_words, "How often books use the words (not part of any score)", "Google Books Ngram Viewer", "https://books.google.com/ngrams/", "every few years"),
    views=(src_views, "Readers of the Wikipedia page on voluntaryism (not part of any score)", "Wikimedia", "https://pageviews.wmcloud.org/", "monthly"),
    news=(src_news, "This week’s news about force and cooperation (not part of any score)", "The GDELT Project", "https://www.gdeltproject.org/", "daily"))

NAMES = {"Burma/Myanmar": "Myanmar", "Democratic Republic of the Congo": "DR Congo", "Republic of the Congo": "Congo Republic", "United States of America": "United States", "The Gambia": "Gambia", "Türkiye": "Turkey"}

# ---------------------------------------------------------------- scoring
def sig(z): return 1 / (1 + np.exp(-z))
def apply(mod, X):
    z = (X[mod["features"]].values.astype(float) - np.array(mod["mean"])) / np.array(mod["sd"])
    return sig(mod["intercept"] + np.nan_to_num(z) @ np.array(mod["coef"]))        # a missing input counts as average, never as zero

def score(man, model):
    v = read("vdem.csv"); vy = int(v.year.max()); sx = shift_features(v); sx = sx[sx.year == vy].set_index("country_text_id")
    x = v[(v.year == vy) & ~v.country_text_id.isin(NOT_STATES)].set_index("country_text_id").copy()
    sk, cd, wd = read("state_killings.csv"), read("conflict_deaths.csv"), read("war_deaths.csv"); f_end = int(man["ucdp_final"]["end_month"]); origin = f_end; w_end = int(man["ucdp_final"].get("war_end", f_end))
    if (STATE / "recent_events.csv").exists():
        e = read("recent_events.csv"); e = e[e.m > f_end]
        if len(e):
            e["year"] = e.m // 12; known = set(json.loads((STATE / "known_dyads.json").read_text())); yr = e.groupby(["dyad", "year"]).best.sum(); hot = {k for k, _ in yr[yr >= 25].index}
            e = e[e.dyad.isin(known | hot)].rename(columns={"type": "type_of_violence"})     # same 25-death entry rule the verified record uses
            ms = set(int(m) for m in man["ucdp_monthly"].get("months", {}));
            while origin + 1 in ms: origin += 1                                          # only advance over months with no gaps
            e = e[e.m <= origin]; s = state_killings(e); sk = pd.concat([sk, s[["gw", "m", "best", "whole"]]]); cd = pd.concat([cd, e[["country_id", "m", "best"]]])
            if w_end == f_end and "war" in e: wd = pd.concat([wd, war_deaths(e)[["gw", "m", "best", "low", "high", "whole"]]]); w_end = origin
    def tot(df, key, a, b): return df[(df.m >= a) & (df.m <= b)].groupby(key).best.sum()
    x["kills12"] = x.gw.map(tot(sk, "gw", origin - 11, origin)).fillna(0); x["kills60"] = x.gw.map(tot(sk, "gw", origin - 59, origin - 12)).fillna(0)
    x["conflict12"] = x.gw.map(tot(cd, "country_id", origin - 11, origin)).fillna(0)
    x["pop"] = read("population.csv").set_index("iso").population.reindex(x.index); need(x["pop"].notna().all(), "population missing")
    x["Lo12"], x["Lo60"], x["Ll12"], x["lpop"] = np.log1p(x.kills12), np.log1p(x.kills60), np.log1p(x.conflict12), np.log(x["pop"])
    x["p25"] = apply(model["kill25"], x); x["p100"] = np.minimum(apply(model["kill100"], x), x.p25); x["p1000"] = np.minimum(apply(model["kill1000"], x), x.p100)
    m = model["kill25"]; Z = np.c_[np.ones(len(x)), (x[m["features"]].values - np.array(m["mean"])) / np.array(m["sd"])]; b = sig(Z @ np.array(m["bootstrap"]).T); x["p25lo"], x["p25hi"] = np.quantile(b, .1, axis=1), np.quantile(b, .9, axis=1)
    x["pworse"], x["pfreer"] = np.minimum(apply(model["less_free"], sx.reindex(x.index)), SHIFT_CAP), np.minimum(apply(model["freer"], sx.reindex(x.index)), SHIFT_CAP)
    col = lambda f, c: read(f).set_index("iso")[c].reindex(x.index)
    x["tax"], x["slav"] = col("tax.csv", "tax"), col("slavery.csv", "slavery_per_1000")
    # LEFT: three pillars, each 0-100, simple average
    ww = read("wars.csv"); ww = ww[ww.role != "peacekeeping"]; wy = int(ww.year.max()); f5 = wd[(wd.m > w_end - 60) & (wd.m <= w_end)].groupby("gw")[["best", "low", "high"]].sum() / 5
    x["wdead"], x["wlow"], x["whigh"] = (x.gw.map(f5[c]).fillna(0) for c in ("best", "low", "high")); x["wars"] = x.gw.map(ww[ww.year > wy - 5].groupby("gw").size()).fillna(0) / 5
    x["wall"], x["wyears"] = x.gw.map(wd.groupby("gw").best.sum()).fillna(0), x.gw.map(ww.groupby("gw").year.nunique()).fillna(0)                                      # the whole record: war deaths since 1989, years at war since 1946
    x["K1"], x["K2"], x["K3"] = 100 * x.p25, 100 * (1 - x.v2clkill_osp / 4), war_points(x.wdead, x.wars); x["K"] = x[["K1", "K2", "K3"]].mean(axis=1)
    x["C1"], x["C2"] = x["T"], 100 - freedom_house(x.index, [vy])[vy]; x["C"] = x[["C1", "C2"]].mean(axis=1)
    x["S1"] = 100 * (1 - (x.v2clslavem_osp + x.v2clslavef_osp) / 8); x["S2"] = 100 * (np.log(x.slav / .5) / math.log(104.6 / .5)).clip(0, 1); x["S3"] = x.tax; x["dlevel"], x["dmonths"] = col("draft.csv", "level").astype(float), col("draft.csv", "months").astype(float); x["S4"] = draft_points(x.dlevel, x.dmonths); x["S"] = x[["S1", "S2", "S3", "S4"]].mean(axis=1)
    x["D"] = x[["K", "C", "S"]].mean(axis=1)
    # RIGHT: the exact opposite end of the same line. The left asks whether ANY of these harms is present. The right asks whether ALL of them are gone,
    # whether people have outgrown the belief in authority, and whether the state itself is gone. All three are needed, so they multiply.
    x["F"] = (100 - x.K) * (100 - x.C) * (100 - x.S) / 1e4                                                                                                            # tyranny absent; never above 100 - D
    m = read("minds.csv").set_index("iso")[MINDS].reindex(x.index); x[MINDS] = m; x["asked"] = m.notna().all(axis=1)
    x["R"], x.attrs["est_miss"], x.attrs["est_sd"] = fill_minds(m.min(axis=1).where(x.asked), x.D)                                                                                       # rejects authority: whoever has outgrown it says so on all four, so the lowest is the ceiling
    x["birth"], x["school"], x["spend"] = col("births.csv", "births_registered"), col("schooling.csv", "compulsory_years"), col("spending.csv", "spending")
    x["U1"], x["U2"] = 100 - x.birth.fillna(100), 100 * (1 - x.school.fillna(10) / 18).clip(0, 1); x["U"] = x[["U1", "U2"]].mean(axis=1)                          # no state claims on you
    x["M1"], x["M2"] = 100 - x.spend.fillna(x.spend.median()).clip(0, 100), 100 * x.v2clstown_osp / 4; x["M"] = x.M1 * x.M2 / 100                                       # free market
    x["G"] = x.U * x.M / 100; x["O"] = np.minimum(x.G, x.R)                                                                                                           # a missing state counts only as far as people have outgrown it; collapse earns nothing
    x["V"] = x.F * x.R * x.O / 1e4
    x["voluntaryist"] = (x[["F", "R", "O"]] >= 95).all(axis=1) & (x.v2svstterr == 0)                                                                                  # the yes-or-no test: every condition met and nobody ruling
    x[["ev0", "ev1", "ev2"]] = still(x).values; x["ev3"] = (x.v2svstterr > 0).astype(float)
    x.attrs["kall"] = float(sk.whole.sum())                                                                                                                           # every civilian on record since 1989, countries that no longer exist included
    yr = sk.assign(y=sk.m // 12).groupby(["gw", "y"]).best.sum().reset_index(); g = yr.loc[yr.groupby("gw").best.idxmax()].set_index("gw")
    x["kall"], x["kworst"], x["kworstn"] = x.gw.map(yr.groupby("gw").best.sum()).fillna(0), x.gw.map(g.y), x.gw.map(g.best)                                              # the whole record since 1989, and its worst year
    for k in (1, 5): x[f"d{k}"] = x["T"] - v[v.year == vy - k].set_index("country_text_id")["T"].reindex(x.index)
    x["rD"], x["rV"] = x.D.rank(ascending=False).astype(int), x.V.rank(ascending=False).astype(int)
    x.attrs.update(killings=sk, conflict=cd, wars=wd, war_list=ww, war_end=w_end, war_year=wy)
    return x, origin, vy

def margins(x, n=4000):
    """How far off could each score be? Redraw every uncertain input 4,000 times and see how much the scores move. 90% of the draws fall inside the range.
    Covered: disagreement among V-Dem's experts and between V-Dem and Freedom House, the killing forecast, UCDP's low and high counts of war deaths, and survey sampling or estimation.
    Not covered: taxes, the draft, spending, births and slavery rates, which come without published margins."""
    g = np.random.default_rng(7); q = read("vdem_ranges.csv").set_index("iso").reindex(x.index); q = q.fillna(q.median()); N = lambda: g.standard_normal((len(x), n)); col = lambda c: x[c].values[:, None].astype(float); lg = lambda p: np.log(p / (1 - p))
    p, lo, hi = (np.clip(col(c), 1e-5, 1 - 1e-5) for c in ("p25", "p25lo", "p25hi")); K1 = 100 * sig(lg(p) + (lg(hi) - lg(lo)) / 2.563 * N())
    osp = lambda c, k: np.clip(col(c) + q[k].values[:, None] * N(), 0, 4); idx = lambda c, k: np.clip(col(c) + q[k].values[:, None] * N(), 0, 1)
    spread = np.log(np.maximum(col("whigh"), 1) / np.maximum(col("wlow"), 1)) / 3.29; K3 = war_points(np.maximum(col("wdead"), .01) * np.exp(np.clip(spread, 0, 3) * N()), col("wars"))
    K = (K1 + 100 * (1 - osp("v2clkill_osp", "kill") / 4) + K3) / 3; C1 = 100 * (1 - (idx("v2x_civlib", "civ") + idx("v2x_rule", "rule")) / 2); gap = float((x.C1 - x.C2 - (x.C1 - x.C2).mean()).std() / math.sqrt(2)); C2 = np.clip(col("C2") + gap * N(), 0, 100); C = np.where(np.isfinite(C2), (C1 + C2) / 2, C1)      # Freedom House gives no margin, so it gets the typical disagreement between the two sources
    S1 = 100 * (1 - (osp("v2clslavem_osp", "slm") + osp("v2clslavef_osp", "slf")) / 8); rest = x[["S2", "S3", "S4"]].values.astype(float); k = 1 + np.isfinite(rest).sum(1); S = (S1 + np.nansum(rest, 1)[:, None]) / k[:, None]
    r = np.clip(col("R"), .3, 99.7); R = np.where(x.asked.values[:, None], np.clip(r + np.sqrt(2 * r * (100 - r) / 1200) * N(), 0, 100), 100 * sig(lg(r / 100) + x.attrs["est_sd"] * N()))      # 1,200 people per survey, doubled for clustered sampling
    G = col("U") * col("M1") * (100 * osp("v2clstown_osp", "own") / 4) / 1e4; D = (K + C + S) / 3; V = (100 - K) * (100 - C) * (100 - S) / 1e4 * R * np.minimum(G, R) / 1e4; w = (x["pop"] / x["pop"].sum()).values
    for c, a in (("D", D), ("V", V)): x[c + "lo"], x[c + "hi"] = np.quantile(a, .05, axis=1), np.quantile(a, .95, axis=1)
    return [np.quantile(w @ D, [.05, .95]).tolist(), np.quantile(w @ V, [.05, .95]).tolist()]

def trend(x, model, origin, vy):
    """The same tyranny and voluntaryism scores for every year since 1995. Killing, war, repression, forced labor and government ownership are measured every year.
    Slavery rates, taxes, the draft, survey answers and population are held at today's values, so any change comes only from things that were really measured again."""
    v, sk, cd, wd, ww, w_end, wy = read("vdem.csv"), *(x.attrs[k] for k in ("killings", "conflict", "wars", "war_list", "war_end", "war_year")); pop = x["pop"]; out = {}; fh = freedom_house(x.index, range(int(v.year.min()), vy + 1))
    tot = lambda d, k, a, b, key, c="best": key.map(d[(d.m >= a) & (d.m <= b)].groupby(k)[c].sum()).fillna(0)
    for y in range(int(v.year.min()), vy + 1):
        z, e = v[v.year == y].set_index("country_text_id").reindex(x.index), y * 12 + 11
        f = z.assign(Lo12=np.log1p(tot(sk, "gw", e - 11, e, x.gw)), Lo60=np.log1p(tot(sk, "gw", e - 59, e - 12, x.gw)), Ll12=np.log1p(tot(cd, "country_id", e - 11, e, x.gw)), lpop=np.log(pop))
        e2, y2 = min(e, w_end), min(y, wy); both = pd.concat([z["T"], 100 - fh[y]], axis=1)
        t = pd.DataFrame(dict(K2=100 * (1 - z.v2clkill_osp / 4), C=both.mean(axis=1).where(z["T"].notna()), wdead=tot(wd, "gw", e2 - 59, e2, x.gw) / 5, wars=x.gw.map(ww[(ww.year > y2 - 5) & (ww.year <= y2)].groupby("gw").size()).fillna(0) / 5, S1=100 * (1 - (z.v2clslavem_osp + z.v2clslavef_osp) / 8), own=100 * (1 - z.v2clstown_osp / 4), unel=100 * (z.v2x_polyarchy < .5).where(z.v2x_polyarchy.notna())))
        t["K3"] = war_points(t.wdead, t.wars); t["K"] = (100 * apply(model["kill25"], f) + t.K2 + t.K3) / 3; t["S"] = pd.concat([t.S1, x.S2, x.S3, x.S4], axis=1).mean(axis=1); t["D"] = t[["K", "C", "S"]].mean(axis=1, skipna=False)
        t["V"] = (100 - t.K) * (100 - t.C) * (100 - t.S) / 1e4 * x.R * np.minimum(x.U * x.M1 * (100 - t.own) / 1e4, x.R) / 1e4; t["kills"] = tot(sk, "gw", e - 59, e, x.gw) / 5; out[y] = t
    now = out[vy].copy(); now[["K", "D", "V", "wdead", "wars"]] = x[["K", "D", "V", "wdead", "wars"]]; now["kills"] = tot(sk, "gw", origin - 59, origin, x.gw) / 5; base = vy - PAST; old = out[base]                    # today's scores use the newest killings
    mean = lambda s: float((s.dropna() * pop[s.dropna().index]).sum() / pop[s.dropna().index].sum()); five = lambda e: float(sk[(sk.m > e - 60) & (sk.m <= e)].whole.sum() / 5); rows = []
    for k, a, b in (("repression", old.C, now.C), ("political_killing", old.K2, now.K2), ("forced_labor", old.S1, now.S1), ("unelected", old.unel, now.unel), ("ownership", old.own, now.own)): rows.append([k, base, mean(a), vy, mean(b)])
    rows.insert(2, ["killed", base, five(base * 12 + 11), int((origin) // 12), five(origin)]); five = lambda e: float(wd[(wd.m > e - 60) & (wd.m <= e)].whole.sum() / 5); rows.insert(3, ["war", base, five(base * 12 + 11), int(w_end // 12), five(w_end)])
    past = {}
    for k, name, c in (("spending", "spending", x.spend), ("taxes", "tax", x.tax)):
        p = STATE / f"{name}_past.csv"
        if not p.exists(): continue
        a = read(p.name).drop_duplicates("iso").set_index("iso"); s = a.iloc[:, 0].reindex(x.index); j = s.notna() & c.notna(); past[k] = s
        if j.sum() >= 100: rows.append([k, int(a.year.max()), mean(s[j]), int(read(f"{name}.csv").year.max()), mean(c[j])])
    move = (now.D - old.D); lim = STEADY["country"]; big = (now.unel - old.unel).abs() * pop
    flips = [NAMES.get(n, n) for n in x.country_name[big.sort_values(ascending=False).index[:1]]] if big.max() > .02 * 100 * pop.sum() else []
    flip = None
    if flips:
        i = big.idxmax(); s = pd.Series({y: out[y].unel[i] for y in out}); flip = [flips[0], int(max(y for y in s.index if y > base and s[y] != s.get(y - 1, s[y])))]
    order = move.dropna().sort_values(); label2 = lambda i: [i, round(float(move[i]), 1)]
    world = dict(base=base, D0=round(mean(old.D), 1), D1=round(mean(now.D), 1), V0=round(mean(old.V), 2), V1=round(mean(now.V), 2), rows=[[k, a, round(b, 1), c, round(d, 1)] for k, a, b, c, d in rows], flip=flip,
                 toward=int((move >= lim).sum()), away=int((move <= -lim).sum()), same=int((move.abs() < lim).sum()), worst=[label2(i) for i in order.index[::-1][:5]], best=[label2(i) for i in order.index[:5]], steady=STEADY,
                 years=list(out), D=[round(mean(out[y].D), 2) for y in out], V=[round(mean(out[y].V), 3) for y in out], origin=label(origin))
    one = lambda s, i, n=1: None if pd.isna(s.get(i, np.nan)) else round(float(s[i]), n)
    each = {i: dict(D=[one(out[y].D, i) for y in out], V0=one(old.V, i, 2), now=[one(now[c], i) for c in ("C", "K2", "kills", "wdead", "S1", "own")] + [one(x.spend, i), one(x.tax, i)],
                    was=[one(old[c], i) for c in ("C", "K2", "kills", "wdead", "S1", "own")] + [one(past[k], i) if k in past else None for k in ("spending", "taxes")]) for i in x.index}
    need(abs(world["D1"] - (x.D * pop).sum() / pop.sum()) < .06, "trend does not end at today's score"); return world, each, out

def fill_minds(r, d):
    """87 countries were never surveyed. Estimate them from how tyrannical their state is, and measure how far off that is by hiding each surveyed country in turn."""
    k = r.notna(); need(k.sum() >= 80, "survey answers missing"); X, y = np.c_[np.ones(k.sum()), d[k]], np.log(r[k].clip(1, 99) / (100 - r[k].clip(1, 99))).values
    fit = lambda A, b: np.linalg.lstsq(A, b, rcond=None)[0]; b = fit(X, y); n = np.arange(len(y))
    miss = [abs(100 * sig(X[i] @ fit(X[n != i], y[n != i])) - r[k].values[i]) for i in n]
    return r.fillna(100 * sig(b[0] + b[1] * d)), float(np.median(miss)), float(np.std(y - X @ b, ddof=2))

def index_checks(x):
    """How opposite are the two ends, how much do ranks depend on our choice of equal weights, and do they agree with an outside index?"""
    r = np.random.default_rng(5); L, R = x[["K", "C", "S"]].values, np.log(x[["F", "R", "O"]].values.clip(.1)); rk = lambda a: (-a).argsort(0).argsort(0) + 1
    a, b = rk(L @ r.dirichlet([2, 2, 2], 500).T), rk(R @ r.dirichlet([2, 2, 2], 500).T); q = len(x) // 4; risky = x.p25 > .5
    x["rDlo"], x["rDhi"], x["rVlo"], x["rVhi"] = (np.quantile(q, t, axis=1).round().astype(int) for q in (a, b) for t in (.1, .9))
    h = read("hfi.csv").set_index("iso").hfi.reindex(x.index); k = h.notna(); t = x.tax.notna()
    c = lambda u, w, m: round(float(np.corrcoef(u[m].rank(), w[m].rank())[0, 1]), 2)
    return dict(opposite=c(x.V, x.D, x.D.notna()), quarter=q, both=int(((x.rD <= q) & (x.rV <= q)).sum()), free_worst_rD=int(x.rD[x.rV <= q].min()), risky=int(risky.sum()), risky_best_rV=int(x.rV[risky].min()) if risky.any() else None,
                asked=int(x.asked.sum()), est_miss=round(x.attrs["est_miss"], 1), hfi_n=int(k.sum()), hfi_right=c(x.V, h, k), hfi_left=c(x.D, h, k), rank_move_left=int(np.median(np.abs(a - x.rD.values[:, None]))), rank_move_right=int(np.median(np.abs(b - x.rV.values[:, None]))),
                tax_n=int(t.sum()), tax_control=c(x.tax, x.C, t), tax_killing=c(x.tax, x.K, t))

def gates(x, prev, big_change):
    need(len(x) >= 168, f"only {len(x)} countries"); c = ["K", "C", "S", "D", "F", "R", "O", "G", "V", "p25", "pworse", "pfreer"]
    need(np.isfinite(x[c].values).all(), "a score is not a number"); need((x.D + x.V <= 100.001).all(), "the two ends overlap"); need(x[["K", "C", "S", "D", "F", "R", "O", "G", "V"]].stack().between(0, 100).all() and x[["p25", "pworse", "pfreer"]].stack().between(0, 1).all(), "a score is out of range")
    need(4 <= x.p25.sum() <= 45, f"world total implausible: {x.p25.sum():.1f}")
    for a, b, low, what in (("C1", "C2", .85, "V-Dem and Freedom House"), ("K1", "K2", .6, "the killing records and the experts")):          # two sources watch each other: if they stop agreeing, one of them is damaged
        k = x[a].notna() & x[b].notna(); t = x[a][k].corr(x[b][k], method="spearman"); need(k.sum() > 140 and t > low, f"{what} no longer agree ({t:.2f}, {int(k.sum())} countries)")
    if prev:
        a = pd.Series({k: r["D"] for k, r in prev["countries"].items()}); j = a.index.intersection(x.index); r = np.corrcoef(a[j], x.D[j])[0, 1]; jump = (a[j] - x.D[j]).abs().max()
        for p in "KCSRO": o = pd.Series({k: q[p] for k, q in prev["countries"].items()}); t = np.corrcoef(o[j], x[p][j])[0, 1]; need(t > (.6 if big_change else .93), f"part {p} moved too much at once (r={t:.3f})")
        need(r > (.93 if big_change else .985) and jump < (60 if big_change else 35), f"scores moved too much at once (r={r:.3f}, largest jump {jump:.0f})")

def spans(y):
    """[1967, 1968, 1975] -> '1967 to 1968 and 1975'"""
    y = sorted(y); r = []
    for t in y:
        if r and t == r[-1][1] + 1: r[-1][1] = t
        else: r.append([t, t])
    r = [str(a) if a == b else f"{a} to {b}" for a, b in r]; return r[0] if len(r) == 1 else ", ".join(r[:-1]) + " and " + r[-1]

def reasons(x, vy):
    """Everything the page needs to say why: most restricted freedoms, what moved in five years, dates, and past mass killings."""
    f = read("freedoms.csv"); f["who"] = f.who.fillna(""); tops = [t for _, _, t in FREEDOMS]; now, old = f[f.year == f.year.max()], f[f.year == f.year.min()].set_index(["iso", "item"]).score; R = {}
    s = read("since.csv"); mk = read("mass_killings_1945_2014.csv"); mk = mk[(mk.start == 1) | (mk.ongoing == 1)].groupby("iso").year.apply(list); order = ["slavery", "kings", "unelected"]
    for i, q in now.groupby("iso"):
        if i not in x.index: continue
        a = q[(q.item < IN_SCORE) & (q.level < q.item.map(lambda k: tops[k]))].sort_values("score"); d = [(int(r.item), float(old.get((i, r.item), np.nan)), float(r.score)) for r in q.itertuples() if r.item != IN_SCORE + 2]
        d = sorted((t for t in d if t[1] == t[1] and abs(t[2] - t[1]) >= .5), key=lambda t: -abs(t[2] - t[1]))[:4]; lv = q.set_index("item").level
        R[i] = dict(fr=[[int(r.item), int(r.level), r.who] for r in a.head(5).itertuples()], ch=[[k, round(p, 1), round(n, 1)] for k, p, n in d], lv=[None if IN_SCORE + j not in lv.index else int(lv[IN_SCORE + j]) for j in range(3)])
    for i, q in s.groupby("iso"):
        if i in R: q = q.set_index("step"); R[i]["st"] = [[int(q.kind[k]), int(q.year[k])] if k in q.index else None for k in order]
    for i, y in mk.items():
        if i in R: R[i]["mk"] = spans(y)
    low = now[(now.item < IN_SCORE) & (now.level <= 1) & now.iso.isin(x.index)].groupby("item").iso.nunique().sort_values(ascending=False)
    return R, [[int(k), int(n)] for k, n in low.items()], int(f.year.min())

def change_log(prev, C, day):
    """Which scores moved since the last publish, and which part moved them most."""
    p = DATA / "changes.json"; log = json.loads(p.read_text()) if p.exists() else []
    if prev and prev.get("format") == FORMAT:
        for i, c in C.items():
            o = prev["countries"].get(i)
            if not o: continue
            dD, dV = c["D"] - o["D"], c["V"] - o["V"]
            if abs(dD) >= .5: log.append(dict(day=day, iso=i, side="D", a=o["D"], b=c["D"], why=max("KCS", key=lambda k: abs(c[k] - o[k]))))
            elif abs(dV) >= .1: log.append(dict(day=day, iso=i, side="V", a=o["V"], b=c["V"], why=max("FRO", key=lambda k: abs(c[k] - o[k]))))
    log = sorted(log, key=lambda r: (r["day"], abs(r["b"] - r["a"]) * (1 if r["side"] == "D" else 3)), reverse=True)[:200]; write_json(p, log); return log

def pulse(x):
    f = STATE / "news_daily.csv"
    if not f.exists(): return {}
    n = pd.read_csv(f, keep_default_na=False); days = sorted(n.day.unique())
    if len(days) < 21: return {}
    wk = n[n.day.isin(days[-7:])].groupby("iso")[["total", "force", "coop"]].sum(); base = n[n.day.isin(days[:-7])].groupby("iso")[["total", "force", "coop"]].sum(); out = {}
    def rel(a, b, k): return None if a.total < 300 or b.total < 900 or b[k] < 20 else round(100 * ((a[k] / a.total) / (b[k] / b.total) - 1))
    for i in wk.index.intersection(base.index): out[i] = [rel(wk.loc[i], base.loc[i], "force"), rel(wk.loc[i], base.loc[i], "coop")]
    out["WORLD"] = [rel(wk.sum(), base.sum(), "force"), rel(wk.sum(), base.sum(), "coop")]; out["day"] = days[-1]; return out

def live_record(x, origin, man):
    """Freeze this month's forecasts, then grade any forecast whose 12 months are up."""
    d = DATA / "forecasts"; d.mkdir(exist_ok=True); f = d / f"{label(origin)}.csv"
    if not f.exists() and man["ucdp_monthly"].get("months"): x[["gw", "p25", "p100"]].round(4).to_csv(f, index_label="iso")
    sk = read("state_killings.csv"); res = []
    if (STATE / "recent_events.csv").exists():
        e = read("recent_events.csv").rename(columns={"type": "type_of_violence"}); e = e[e.m > int(man["ucdp_final"]["end_month"])]
        if len(e): sk = pd.concat([sk, state_killings(e)[["gw", "m", "best"]]])
    for g in sorted(d.glob("*.csv")):
        y, m = map(int, g.stem.split("-")); o = month(y, m)
        if o + 12 > origin: continue
        p = pd.read_csv(g); h = p.gw.map(sk[(sk.m > o) & (sk.m <= o + 12)].groupby("gw").best.sum()).fillna(0) >= 25
        res.append(dict(made=g.stem, predicted=round(float(p.p25.sum()), 1), happened=int(h.sum()), brier=round(float(((p.p25 - h) ** 2).mean()), 4)))
    return res

def export(x, C, past, origin, vy):
    """Two plain tables anyone can open in a spreadsheet. data/CODEBOOK.md explains every column."""
    a = pd.DataFrame(dict(iso3=x.index, country=[C[i]["n"] for i in x.index], tyranny=x.D, tyranny_low90=x.Dlo, tyranny_high90=x.Dhi, voluntaryism=x.V, voluntaryism_low90=x.Vlo, voluntaryism_high90=x.Vhi, milder_government_rule=100 - x.D - x.V, rank_tyranny=x.rD, rank_voluntaryism=x.rV,
        killing_and_war=x.K, repression=x.C, forced_labor_draft_and_taxes=x.S, freedom_from_tyranny=x.F, reject_authority=x.R, reject_authority_surveyed=x.asked.astype(int), independence_from_government=x.O, chance_kills_25=100 * x.p25, chance_kills_100=100 * x.p100, chance_kills_1000=100 * x.p1000,
        chance_more_repressive=100 * x.pworse, chance_less_repressive=100 * x.pfreer, civilians_killed_12m=x.kills12, civilians_killed_prior_48m=x.kills60, conflict_deaths_12m=x.conflict12, political_killing_rating=x.v2clkill_osp, civil_liberties=100 * x.v2x_civlib, rule_of_law=100 * x.v2x_rule,
        forced_labor_rating=(x.v2clslavem_osp + x.v2clslavef_osp) / 2, modern_slavery_per_1000=x.slav, tax_pct_gdp=x.tax, war_deaths_per_year_counted=x.wdead, wars_at_a_time=x.wars, war_deaths_counted_since_1989=x.wall, years_at_war_since_1946=x.wyears, killing_forecast_points=x.K1, political_killing_points=x.K2, war_points=x.K3, repression_vdem=x.C1, repression_freedom_house=x.C2, draft_level=x.dlevel, draft_months=x.dmonths, draft_points=x.S4, forced_labor_points=x.S1, modern_slavery_points=x.S2, births_registered_pct=x.birth, compulsory_school_years=x.school, gov_spending_pct_gdp=x.spend, state_ownership_rating=x.v2clstown_osp, population=x["pop"]))
    a.round(3).sort_values("tyranny", ascending=False).to_csv(DATA / "scores.csv", index=False)
    if past: pd.concat([t.assign(iso3=t.index, year=y) for y, t in past.items()])[["iso3", "year", "D", "V", "K", "C", "S", "S1", "K2", "own", "kills", "K3", "wdead", "wars"]].rename(columns=dict(K3="war_points", wdead="war_deaths_per_year_counted", wars="wars_at_a_time", D="tyranny", V="voluntaryism", K="killing_and_war", C="repression", S="forced_labor_draft_and_taxes", S1="forced_labor", K2="political_killing", own="government_ownership", kills="civilians_killed_per_year_5y")).round(3).sort_values(["iso3", "year"]).to_csv(DATA / "trend.csv", index=False)

def main():
    offline = "--offline" in sys.argv; mf = STATE / "manifest.json"; man = json.loads(mf.read_text()); log = []; big = False
    backup = Path(tempfile.mkdtemp()) / "state"; shutil.copytree(STATE, backup)
    for k, (fn, *_rest) in SOURCES.items():
        m = man.setdefault(k, {})
        if fn is None or offline: continue
        try:
            r = fn(m); m.update(status="ok", checked=NOW.isoformat(timespec="minutes")); m.pop("problem", None)
            if r: big |= k in ("ucdp_final", "vdem", "ucdp_monthly"); m.update(r, updated=NOW.date().isoformat())
            log.append(f"{k}: {'NEW ' + str(m.get('version')) if r else 'no change'}")
        except Exception as e:
            m.update(status="holding last good copy", checked=NOW.isoformat(timespec="minutes"), problem=f"{type(e).__name__}: {str(e)[:160]}"); log.append(f"{k}: KEPT LAST GOOD COPY ({m['problem']})")
    write_json(mf, man, indent=1); model, val = json.loads((DATA / "model.json").read_text()), json.loads((DATA / "validation.json").read_text())
    pj = DATA / "latest.json"; prev = json.loads(pj.read_text()) if pj.exists() else None
    try: x, origin, vy = score(man, model); gates(x, prev, big or not prev or prev["model"]["meta"] != model["meta"] or prev.get("format") != FORMAT)
    except Exception as e:                                                         # put yesterday's inputs back, so tomorrow starts clean and tries again
        shutil.rmtree(STATE); shutil.copytree(backup, STATE); man = json.loads(mf.read_text())
        man["publish"] = dict(status="held", problem=str(e)[:200], at=NOW.isoformat(timespec="minutes")); write_json(mf, man, indent=1)
        print("\n".join(log)); print("PUBLISH HELD, the last good numbers stay up:", e); return 3
    man["publish"] = dict(status="ok", at=NOW.isoformat(timespec="minutes")); write_json(mf, man, indent=1)
    checks = index_checks(x); years = {f: read(f).set_index("iso").year.to_dict() for f in ("tax.csv", "births.csv", "spending.csv", "schooling.csv")}; dn = read("draft.csv").set_index("iso")
    yy = lambda f, i: None if pd.isna(years[f].get(i, np.nan)) else int(years[f][i])
    try: why, low, since_year = reasons(x, vy)
    except Exception as e: why, low, since_year = {}, [], None; log.append(f"why: left out today ({type(e).__name__}: {e})")       # explanations are extra; they never hold up the numbers
    r2 = lambda t, n=1: None if pd.isna(t) else round(float(t), n); P = pulse(x); W = x["pop"] / x["pop"].sum(); w = lambda c: r2((x[c] * W).sum())
    def count(p, key):                                     # range = how far this same forecast missed in past years, not a textbook formula
        miss = [q["happened"] - q["predicted"] for q in val[key]["yearly"]]; e = float(p.sum()); return [r2(e), max(0, round(e + np.quantile(miss, .1))), round(e + np.quantile(miss, .9))]
    C = {i: dict(n=NAMES.get(r.country_name, r.country_name), D=r2(r.D), V=r2(r.V, 2), K=r2(r.K), C=r2(r.C), S=r2(r.S), F=r2(r.F), R=r2(r.R), O=r2(r.O), G=r2(r.G), U=r2(r.U), M=r2(r.M), yes=bool(r.voluntaryist), ev=[r2(r[f"ev{i}"], 0) for i in range(4)], q=[r2(r[i]) for i in MINDS] if r.asked else None, rD=int(r.rD), rV=int(r.rV), qD=[int(r.rDlo), int(r.rDhi)], qV=[int(r.rVlo), int(r.rVhi)],
                 p=[r2(r.p25, 4), r2(r.p25lo, 4), r2(r.p25hi, 4), r2(r.p100, 4), r2(r.p1000, 4)], up=r2(r.pworse, 3), dn=r2(r.pfreer, 3), d5=r2(r.d5), d1=r2(r.d1),
                 k12=int(r.kills12), k60=int(r.kills60), c12=int(r.conflict12), vk=r2(r.v2clkill_osp, 2), vkm=r2(r.v2clkill, 4), civ=r2(100 * r.v2x_civlib, 2), rule=r2(100 * r.v2x_rule), fl=r2((r.v2clslavem_osp + r.v2clslavef_osp) / 2, 2),
                 sl=r2(r.slav), tax=r2(r.tax), pop=int(r["pop"]), S1=r2(r.S1), S2=r2(r.S2), br=r2(r.birth), sch=r2(r.school, 0), sp=r2(r.spend), U1=r2(r.U1), U2=r2(r.U2), M1=r2(r.M1), M2=r2(r.M2), own=r2(r.v2clstown_osp, 2), terr=r2(r.v2svstterr, 0), K1=r2(r.K1), K2=r2(r.K2), K3=r2(r.K3), C1=r2(r.C1), C2=r2(r.C2), S4=r2(r.S4), war=[r2(r.wdead, 0), r2(r.wars), int(r.wall), int(r.wyears)], draft=[None if pd.isna(dn.level[i]) else int(dn.level[i]), dn.note[i], None if pd.isna(dn.months[i]) else float(dn.months[i]), int(dn.disputed[i])], f=P.get(i), yr=[yy("tax.csv", i), yy("births.csv", i), yy("spending.csv", i), yy("schooling.csv", i)], kh=[int(r.kall), None if pd.isna(r.kworst) else int(r.kworst), None if pd.isna(r.kworstn) else int(r.kworstn)], **why.get(i, {})) for i, r in x.sort_values("country_name").iterrows()}
    end = origin + 12; rng = margins(x)
    try: heading, each, past = trend(x, model, origin, vy)
    except Exception as e: heading, each, past = None, {}, None; log.append(f"trend: left out today ({type(e).__name__}: {e})")
    for i, c in C.items(): c["D90"], c["V90"] = [r2(x.Dlo[i]), r2(x.Dhi[i])], [r2(x.Vlo[i], 2), r2(x.Vhi[i], 2)]; c["tr"] = each.get(i)
    try:
        extra, own, long = sol.build(x, read, STATE); long["country"] = long.iso.map({i: c["n"] for i, c in C.items()}); info = {m[0]: (m[1], "solution" if m[2] > 0 else "problem") for m in sol.MEASURES}
        json.dumps([extra, own], allow_nan=False)                                                                     # a broken number stops here, not at the scores
        for i, c in C.items(): c.update(own[i])
        long = long[long.key.isin(info)]; pd.DataFrame(dict(iso3=long.iso, country=long.country, theme=long.key.map(lambda k: info[k][0]), side=long.key.map(lambda k: info[k][1]), measure=long.key, year=long.y1.astype(int), value=long.v1.round(3), earlier_year=long.y0.where(long.v0.notna()).astype("Int64"), earlier_value=long.v0.round(2))).to_csv(DATA / "solutions.csv", index=False)
    except Exception as e: extra = None; log.append(f"solutions: left out today ({type(e).__name__}: {e})")             # shown beside the scores, so it can never hold them up
    try:
        table, moral = sol.morality(x, read, STATE); json.dumps(moral, allow_nan=False)
        for i, c in C.items(): c["mo"] = [None if pd.isna(table[k][i]) else round(float(table[k][i]), 1) for k in ("officials", "people", "all", "free")]
        if extra: pd.DataFrame(dict(iso3=x.index, country=[C[i]["n"] for i in x.index], solutions_standing=[C[i].get("sta", [None] * 5)[0] for i in x.index], problems_standing=[C[i].get("sta", [None] * 5)[1] for i in x.index], tyranny=x.D.round(2), voluntaryism=x.V.round(3), morality_officials=table.officials.round(2), morality_people=table.people.round(2), morality_all=table["all"].round(2), freedom=table.free.round(2), **{"no_" + k: table[k].round(2) for k in ("corruption", "torture", "killing", "homicide", "groups", "slavery")})).to_csv(DATA / "standings.csv", index=False)
    except Exception as e: moral = None; log.append(f"morality: left out today ({type(e).__name__}: {e})")
    more = {}
    for name, job in (("agree", lambda: (extras.agreement(x, read), None)), ("ladder", lambda: extras.ladder(x, read)), ("words", lambda: (extras.words(read, STATE), None))):
        try:
            a, own = job(); json.dumps([a, own], allow_nan=False); more[name] = a
            if own:
                for i, c in C.items(): c["lad"] = own[i]
        except Exception as e: more[name] = None; log.append(f"{name}: left out today ({type(e).__name__}: {e})")      # shown beside the scores, so they can never hold them up
    e = read("evolution.csv"); evo = {k: [None if pd.isna(t) else round(float(t), 1) for t in e[k]] for k in ("slavery", "kings", "unelected")}; evo.update(year=[int(t) for t in e.year], countries=[int(t) for t in e.countries])
    med = lambda c: r2(x[c].median())
    out = dict(heading=heading, solutions=extra, morality=moral, **more, format=FORMAT, shift_points=SHIFT_PTS, since_year=since_year, changes=change_log(prev, C, NOW.date().isoformat())[:12], updated=NOW.isoformat(timespec="minutes"), edition="live" if man["ucdp_monthly"].get("months") else "seed", origin=label(origin), window=[label(origin + 1), label(end)], vdem_year=vy, shift_to=vy + 2, news_day=P.get("day"),
               world=dict(D=w("D"), V=r2((x.V * W).sum(), 2), D90=[r2(t) for t in rng[0]], V90=[r2(t, 2) for t in rng[1]], K=w("K"), C=w("C"), S=w("S"), F=w("F"), R=w("R"), O=w("O"), ev=[r2(100 * x[f"ev{i}"].mean()) for i in range(4)], yes=int(x.voluntaryist.sum()), top=NAMES.get(x.country_name[x.V.idxmax()], x.country_name[x.V.idxmax()]), topV=r2(x.V.max()), usualM=r2(100 - x.M1.where(x.spend.notna()).median()), kill25=count(x.p25, "kill25"), up=count(x.pworse, "less_free"), dn=count(x.pfreer, "freer"), pop=int(x["pop"].sum()), countries=len(x), low=low, kall=int(round(x.attrs["kall"], -3)), mid=dict(tax=med("tax"), sl=med("slav"), sch=med("school"), sp=med("spend"), birth=med("birth")), f=P.get("WORLD"), k12=int(x.kills12.sum()), war=[r2(x.attrs["wars"][(x.attrs["wars"].m > x.attrs["war_end"] - 60) & (x.attrs["wars"].m <= x.attrs["war_end"])].whole.sum() / 5, 0), label(x.attrs["war_end"]), x.attrs["war_year"], int(round(x.attrs["wars"].whole.sum(), -3)), int(((x.wars > 0) | (x.wdead >= 25)).sum())], draft=[int((x.dlevel == t).sum()) for t in range(4)] + [r2((W * (x.dlevel >= 2)).sum() * 100, 0)]),
               countries=C, checks=checks, evolution=evo, record=live_record(x, origin, man), model=dict(kill25={k: model["kill25"][k] for k in ("features", "mean", "sd", "coef", "intercept")}, meta=model["meta"]), validation=val,
               sources=[dict(id=k, what=a, who=b, url=u, rhythm=h, covers=man[k].get("covers"), version=man[k].get("version"), status=man[k].get("status", "ok")) for k, (_, a, b, u, h) in SOURCES.items()])
    s = json.dumps(out, separators=(",", ":"), allow_nan=False); need(len(s) > 40_000, "output too small")
    for name, body in (("latest.json", s), ("latest.js", "window.PREDICTOR=" + s + ";")): t = DATA / (name + ".tmp"); t.write_text(body); t.replace(DATA / name)
    export(x, C, past, origin, vy)
    hf = DATA / "history.csv"; h = pd.read_csv(hf) if hf.exists() else pd.DataFrame(); row = pd.DataFrame([dict(date=NOW.date().isoformat(), D=out["world"]["D"], V=out["world"]["V"], governments_expected=out["world"]["kill25"][0], origin=label(origin))])
    h = pd.concat([h[h.date != row.date[0]] if len(h) else h, row]); h.to_csv(hf, index=False)
    print("\n".join(log)); print(f"PUBLISHED {len(x)} countries, killings through {label(origin)}, V-Dem {vy}. World: left {out['world']['D']}, right {out['world']['V']}, governments expected to kill 25+: {out['world']['kill25']}")

if __name__ == "__main__": sys.exit(main() or 0)
