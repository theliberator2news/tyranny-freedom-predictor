"""Shared definitions. Both the trainer and the daily updater import this file,
so a feature can never mean one thing in training and another in production."""
import numpy as np, pandas as pd

M0 = 1989 * 12                                   # first month in the UCDP record (Jan 1989)
COW2GW = {255: 260, 679: 678}                    # V-Dem's country numbers -> UCDP's, where they differ
UCDP_FIX = {340: 345}                            # Serbia appears under two numbers
NOT_STATES = ["PSE", "PSG", "SML", "HKG", "ZZB"] # V-Dem territories with no government code in UCDP
KILL_X = ["Lo12", "Lo60", "Ll12", "v2clkill", "v2x_civlib", "lpop"]
MASS_X = ["Lo12", "Lo60", "v2clkill", "v2x_civlib", "lpop"]
SHIFT_B = ["T", "T2", "up1", "dn1", "up3", "dn3", "mob", "gap", "cs"]
WORSE_X, FREER_X = SHIFT_B + ["wu", "wd"], SHIFT_B + ["wd"]
SHIFT_CAP = .5                                   # the back-test shows shift odds above 50% were overconfident, so they are capped
SHIFT_PTS = 3                                    # "a real shift" = 3 or more points on the 0-100 control score
VDEM_COLS = ["country_text_id", "country_name", "COWcode", "year", "v2x_civlib", "v2x_rule", "v2x_clpol",
             "v2x_clpriv", "v2x_polyarchy", "v2clkill", "v2clkill_osp", "v2clslavem_osp", "v2clslavef_osp",
             "v2clstown_osp", "v2svstterr", "v2cagenmob", "v2csreprss", "v2expathhs", "v2ex_hosw"]

# The V-Dem expert ratings behind the "why" on the page: key, columns (lower one counts), best possible level.
# The first 18 feed the repression score. The last three explain killing, slavery and state ownership.
FREEDOMS = [("press", ["v2mecenefm"], 4), ("journalists", ["v2meharjrn"], 4), ("speech", ["v2cldiscm", "v2cldiscw"], 4), ("academic", ["v2clacfree"], 4),
            ("torture", ["v2cltort"], 4), ("religion", ["v2clrelig"], 4), ("leaving", ["v2clfmove"], 4), ("moving", ["v2cldmovem", "v2cldmovew"], 4),
            ("property", ["v2clprptym", "v2clprptyw"], 5), ("parties", ["v2psparban"], 4), ("opposition", ["v2psoppaut"], 4), ("groups", ["v2csreprss"], 4),
            ("courts", ["v2juhcind"], 4), ("constitution", ["v2exrescon"], 4), ("officials", ["v2clrspct"], 4), ("justice", ["v2clacjstm", "v2clacjstw"], 4),
            ("bribery", ["v2exbribe"], 4), ("laws", ["v2cltrnslw"], 4), ("killing", ["v2clkill"], 4), ("forced", ["v2clslavem", "v2clslavef"], 4), ("owning", ["v2clstown"], 4)]
IN_SCORE = 18

def month(y, m): return y * 12 + m - 1
def label(m): return f"{m // 12}-{m % 12 + 1:02d}"

def tidy_vdem(v):
    v = v[[c for c in VDEM_COLS if c in v]].copy()
    v["year"] = v.year.astype(int)
    v["gw"] = v.COWcode.map(lambda c: COW2GW.get(int(c), int(c)) if pd.notna(c) else -1).astype(int)
    v["T"] = 100 * (1 - (v.v2x_civlib + v.v2x_rule) / 2)      # state control, 0-100
    return v

def still(v):
    """Which old forms of rule does each country-year still live under? 1 = yes, 0 = outgrown, blank = not rated."""
    s = v[["v2clslavem_osp", "v2clslavef_osp"]].min(axis=1)
    return pd.DataFrame(dict(slavery=(s < 1.5).where(s.notna()),                                    # forced labor rated substantial or widespread, for men or women
                             kings=(v.v2expathhs.isin([3, 4]) & (v.v2ex_hosw >= .5)).where(v.v2expathhs.notna()),   # hereditary head of state who controls the cabinet
                             unelected=(v.v2x_polyarchy < .5).where(v.v2x_polyarchy.notna())), index=v.index).astype(float)

def freedoms(raw, years):
    """Every rating for the given years: score on a 0-4 scale, the level in V-Dem's own wording, and w or m where one sex is worse off."""
    v = raw[raw.year.astype(int).isin(years)]; out = []
    for i, (_, cols, top) in enumerate(FREEDOMS):
        if not all(c + s in v for c in cols for s in ("_osp", "_ord")): continue
        o, l = v[[c + "_osp" for c in cols]], v[[c + "_ord" for c in cols]].values; who = np.full(len(v), "", object)
        if len(cols) == 2: who = np.where(l[:, 1] < l[:, 0], "w", np.where(l[:, 0] < l[:, 1], "m", ""))
        out.append(pd.DataFrame(dict(iso=v.country_text_id.values, year=v.year.astype(int).values, item=i, score=(o.min(axis=1) * 4 / top).round(2).values, level=np.nanmin(np.where(np.isnan(l), 9, l), axis=1), who=who)))
    d = pd.concat(out); return d[d.score.notna() & (d.level < 9)].astype({"level": int})

def since(v):
    """When did each country leave slavery, kings and unelected rulers behind? kind: 0 outgrown since, 1 none on record since, 2 always under it on record, 3 came back in."""
    f = still(v); rows = []
    for iso, x in v.assign(**f).sort_values("year").groupby("country_text_id"):
        for k in f.columns:
            y = x.loc[x[k].notna(), ["year", k]]; on = y[y[k] == 1].year; off = y[y[k] == 0].year
            if not len(y): continue
            if y[k].iloc[-1] == 0: kind, yr = (1, y.year.iloc[0]) if not len(on) else (0, off[off > on.max()].min())
            else: kind, yr = (2, y.year.iloc[0]) if not len(off) else (3, on[on > off.max()].min())
            rows.append((iso, k, kind, int(yr)))
    return pd.DataFrame(rows, columns=["iso", "step", "kind", "year"])

def shift_features(v):
    x = v[v.year >= 1900].sort_values(["country_text_id", "year"]).copy()
    g = x.groupby("country_text_id")
    def lag(n):
        y, yr = g["T"].shift(n), g["year"].shift(n)
        return y.where((x.year - yr).abs() == abs(n))
    d1, d3 = x["T"] - lag(1), x["T"] - lag(3)
    x["up1"], x["dn1"], x["up3"], x["dn3"] = d1.clip(lower=0), (-d1).clip(lower=0), d3.clip(lower=0), (-d3).clip(lower=0)
    x["T2"] = (x["T"] - 50) ** 2 / 100
    d2 = x["T"] - lag(2)                                      # how contagious are the times? share of countries that just shifted
    x["wu"] = 100 * x.year.map((d2 >= SHIFT_PTS).groupby(x.year).mean())
    x["wd"] = 100 * x.year.map((d2 <= -SHIFT_PTS).groupby(x.year).mean())
    x["mob"], x["cs"] = x.v2cagenmob, x.v2csreprss
    x["gap"] = 100 * (x.v2x_civlib - x.v2x_polyarchy)         # liberties running ahead of (or behind) elections
    x["y2"] = lag(-2) - x["T"]
    return x

def read_ged(path_or_buf, names=None):
    use = ["id", "year", "code_status", "type_of_violence", "dyad_new_id", "country_id", "date_end", "best", "low", "high", "side_a", "side_b", "gwnoa", "gwnob"]
    g = pd.read_csv(path_or_buf, usecols=use, low_memory=False)
    if len(g) == 0 or pd.isna(pd.to_numeric(g.best, errors="coerce").iloc[-1]): raise ValueError("file is cut off")   # half a download must never pass
    t = pd.to_datetime(g.date_end, errors="coerce")
    g = g[t.notna()].copy(); t = t[t.notna()]
    g["m"] = (t.dt.year * 12 + t.dt.month - 1).astype(int)
    for c in ("best", "low", "high", "country_id", "dyad_new_id", "type_of_violence"): g[c] = pd.to_numeric(g[c], errors="coerce")
    g = g.dropna(subset=["best", "country_id", "dyad_new_id", "type_of_violence"])
    g["country_id"] = g.country_id.astype(int).replace(UCDP_FIX)
    g["war"] = blame(g, {**government_names(g), **(names or {})})
    return g

# ---------------------------------------------------------------- war
# In a war against an armed group, the deaths are counted for the government fighting it. In a war between governments, they are counted for every
# government fighting outside its own country, so being invaded adds nothing. Nobody is asked who was right.
WAR_LOW, WAR_HIGH, WAR_EACH = 25, 50_000, 25      # deaths a year that score 0 and 100 (log scale), and the points for each war a year
PEACEKEEPERS = {432: (2013, 2023), 482: (2014, 2100)}   # Mali and the Central African Republic: UN missions with 49 to 63 troop-sending countries, listed by UCDP as warring parties

def codes(s):
    return [] if pd.isna(s) else [UCDP_FIX.get(int(float(t)), int(float(t))) for t in str(s).replace(";", ",").split(",") if t.strip()]

def government_names(g):
    """UCDP leaves the number out for some coalitions but always writes the names, so learn each government's number from the rows that have it."""
    k = g.gwnoa.notna() & ~g.gwnoa.astype(str).str.contains("[;,]") & ~g.side_a.astype(str).str.contains(", Government of"); d = g[k].drop_duplicates("side_a"); out = {n: codes(c)[0] for n, c in zip(d.side_a, d.gwnoa)}
    k = g.gwnob.notna() & ~g.gwnob.astype(str).str.contains("[;,]") & ~g.side_b.astype(str).str.contains(", Government of"); d = g[k].drop_duplicates("side_b"); out.update({n: codes(c)[0] for n, c in zip(d.side_b, d.gwnob) if n not in out}); return out

def blame(g, names):
    """For each war event, the governments its deaths are counted for, as '2;200'. Empty for killings outside wars between armed sides."""
    def side(code, name):
        c = codes(code)
        return c or [names[n] for n in ("Government of " + t if i else t for i, t in enumerate(str(name).split(", Government of "))) if n in names]
    out = np.full(len(g), "", object); k = np.flatnonzero(g.type_of_violence.values == 1); a, b, na, nb, at = (g[c].values for c in ("gwnoa", "gwnob", "side_a", "side_b", "country_id")); seen = {}
    for i in k:
        key = (str(a[i]), str(b[i]), na[i], nb[i], at[i])
        if key not in seen:
            A, B = side(a[i], na[i]), side(b[i], nb[i]) if str(nb[i]).startswith("Government of ") else []
            seen[key] = ";".join(str(c) for c in ([c for c in A + B if c != at[i]] if B else A) if c > 0)
        out[i] = seen[key]
    return out

def war_deaths(g):
    """One row per event per government. "best" counts in full for each, "whole" is split between them, so the world total never counts a death twice."""
    s = g[(g.war.fillna("") != "")].copy(); s["gw"] = s.war.astype(str).str.split(";"); s["whole"] = s.best / s.gw.str.len(); s = s.explode("gw"); s["gw"] = s.gw.astype(float).astype(int); return s

def read_wars(path_or_buf):
    """UCDP's yearly list of armed conflicts with 25 or more battle deaths, and every government that fought in or sent troops to each of them."""
    d = pd.read_csv(path_or_buf, low_memory=False); d.columns = [c.lower() for c in d.columns]; out = []
    for c, role in (("gwno_a", "main"), ("gwno_b", "main"), ("gwno_a_2nd", "troops"), ("gwno_b_2nd", "troops")):
        t = pd.DataFrame(dict(conflict=d.conflict_id.astype(int), year=d.year.astype(int), at=d.gwno_a.map(lambda s: (codes(s) or [0])[0]), gw=d[c].map(codes), role=role)).explode("gw"); out.append(t[t.gw.notna()])
    w = pd.concat(out).drop_duplicates(["conflict", "year", "gw"]); w["gw"] = w.gw.astype(int)
    un = [r.role == "troops" and r["at"] in PEACEKEEPERS and PEACEKEEPERS[r["at"]][0] <= r.year <= PEACEKEEPERS[r["at"]][1] for _, r in w.iterrows()]; w.loc[un, "role"] = "peacekeeping"
    return w[["conflict", "year", "gw", "role"]].sort_values(["year", "conflict", "role", "gw"])

def war_points(deaths, wars):
    """Two halves: how many people a year died in the wars this government fought, and how many wars a year its troops were in."""
    return (100 * (np.log(np.maximum(deaths, WAR_LOW) / WAR_LOW) / np.log(WAR_HIGH / WAR_LOW)).clip(0, 1) + (WAR_EACH * wars).clip(0, 100)) / 2

def draft_points(level, months):
    """Forced service, in two halves: who is called up (0 nobody, 1 the law or a sign-up list allows it, 2 some, 3 everyone or all men), and for how long (24 months or more is full marks)."""
    who = 100 * level / 3; return ((who + 100 * (months / 24).clip(0, 1)) / 2).where(months.notna(), who)

# ---------------------------------------------------------------- Freedom House, the second source for repression
FH_BANDS = dict(pr={1: 38, 2: 32.5, 3: 26.5, 4: 20.5, 5: 14.5, 6: 8.5, 7: 2.5}, cl={1: 56.5, 2: 48, 3: 39, 4: 30, 5: 21, 6: 12, 7: 3.5})   # middle of each rating band in Freedom House's own conversion table

def fh_ratings(raw, start=1990):
    """Freedom House's 1-7 ratings, as V-Dem's file carries them, turned into points. Used only for years before its 0-100 scores begin."""
    d = raw[raw.year.astype(int) >= start]; s = d.e_fh_pr.map(FH_BANDS["pr"]) + d.e_fh_cl.map(FH_BANDS["cl"]); return pd.DataFrame(dict(iso=d.country_text_id, year=d.year.astype(int), points=s)).dropna()

def state_killings(g):
    """One row per event per government perpetrator. Joint operations count in full for each government in "best",
    and are split between them in "whole", so that world totals never count a death twice."""
    s = g[(g.type_of_violence == 3) & g.gwnoa.notna()].copy()
    s["gw"] = s.gwnoa.astype(str).str.replace(r"\.0$", "", regex=True).str.split(r"[;,]")
    s["whole"] = s.best / s.gw.str.len(); s = s.explode("gw"); s["gw"] = pd.to_numeric(s.gw.astype(str).str.strip(), errors="coerce")
    s = s[s.gw.notna() & (s.gw > 0)]; s["gw"] = s.gw.astype(int).replace(UCDP_FIX)
    return s
