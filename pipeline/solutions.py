"""Solutions and problems: twelve everyday themes, each with one measured solution and one measured problem.

These numbers are shown beside the main scores and never change them. effect() works out why on every run: few countries have
all of them, and adding them to the scores would hardly move the ranking. The page shows that result."""
import numpy as np, pandas as pd

# key, theme, side (1 = solution, -1 = problem), where it comes from, top of the scale, smallest move that counts (world, one country)
MEASURES = [
    ("ask", "learning", 1, "v2edcritical_osp", 3, (1, 5)), ("curriculum", "learning", -1, "v2edcentcurrlm_osp", 3, (1, 5)),
    ("property", "money", 1, "v2xcl_prpty", 1, (1, 5)), ("moneyloss", "money", -1, "wb", 100, (1, 3)),
    ("organic", "food", 1, "organic.csv", 100, None), ("hunger", "food", -1, "wb", 100, (1, 3)),
    ("local", "power", 1, "v2xel_locelec", 1, (1, 5)), ("oneman", "power", -1, "v2x_neopat", 1, (1, 5)),
    ("groups", "community", 1, "v2csprtcpt_osp", 3, (1, 5)), ("camps", "community", -1, "v2cacamps_osp", 4, (1, 5)),
    ("media", "media", 1, "v2xme_altinf", 1, (1, 5)), ("mislead", "media", -1, "-v2smgovdom_osp", 4, (1, 5)),
    ("organize", "tech", 1, "v2smorgavgact_osp", 4, (1, 5)), ("watch", "tech", -1, "-v2smgovsmmon_osp", 4, (1, 5)),
    ("choose", "self", 1, "choice.csv", 100, None), ("obey", "self", -1, "minds.csv", 100, None),
    ("faith", "belief", 1, "v2clrelig_osp", 4, (1, 5)), ("ideology", "belief", -1, "v2exl_legitideol_osp", 4, (1, 5)),
    ("listen", "peace", 1, "v2dlcountr_osp", 5, (1, 5)), ("military", "peace", -1, "wb", 100, (.1, .3)),
    ("notobacco", "health", 1, "wb", 100, (1, 3)), ("covid", "health", -1, "covid_orders.csv", 1096, None),
    ("support", "healing", 1, "choice.csv", 100, None), ("violence", "healing", -1, "v2caviol_osp", 4, (1, 5))]
KEYS = [m[0] for m in MEASURES]
# World Bank series: indicator, lowest and highest believable value, fewest countries. "farmers" is shown as a fact, "homicide" and "income" are used in the morality test. None of the three is a bar.
WB = dict(moneyloss=("FP.CPI.TOTL", 1e-6, 1e12, 120), hunger=("SN.ITK.MSFI.ZS", 0, 100, 100), military=("MS.MIL.XPND.GD.ZS", 0, 80, 120),
          notobacco=("SH.PRV.SMOK", 0, 90, 120), farmers=("SL.AGR.EMPL.ZS", 0, 100, 150), homicide=("VC.IHR.PSRC.P5", 0, 250, 100), income=("NY.GDP.PCAP.PP.KD", 100, 400000, 150))
OLD = dict(homicide=11)       # police numbers arrive slowly, so an older year is accepted; every other series must be at most 6 years old
FARMLAND = 4.7986e9            # hectares of farmland in the world in 2020 (World Bank, AG.LND.AGRI.K2)
COLS = ["key", "iso", "y0", "v0", "y1", "v1"]

def from_vdem(raw, base):
    """Newest rating and the one from the gauge's starting year, both on a 0-100 scale where 100 means the most of that solution or problem."""
    out = []; yr = raw.year.astype(int)
    for key, _, _, col, top, _ in MEASURES:
        c = col.lstrip("-")
        if not c.startswith("v2") or c not in raw: continue
        d = raw.loc[raw[c].notna(), ["country_text_id", c]].assign(year=yr); d["v"] = (100 * d[c] / top).clip(0, 100); y = int(d.year.max())
        if col[0] == "-": d["v"] = 100 - d.v
        a, b = (d[d.year == t].set_index("country_text_id").v for t in (base, y)); t = pd.DataFrame(dict(v0=a, v1=b)).dropna(subset=["v1"]) if y > base else pd.DataFrame(dict(v0=np.nan, v1=b))
        out.append(t.assign(key=key, y0=base, y1=y).rename_axis("iso").reset_index()[COLS])
    return pd.concat(out).round(2).sort_values(["key", "iso"])

def from_worldbank(key, rows, base, past, this_year):
    """rows: iso, year, value for every year. Prices become the share of its value the money lost over ten years."""
    p = rows.pivot_table(index="iso", columns="year", values="value").sort_index(axis=1)
    if key == "moneyloss": p = pd.DataFrame({y: 100 * (1 - p[y - past] / p[y]) for y in p.columns if y - past in p.columns}).clip(-100, 100)
    if key == "notobacco": p = 100 - p
    out = []
    for iso, r in p.iterrows():
        r = r.dropna(); r = r[r.index >= base]
        if not len(r) or r.index[-1] < this_year - OLD.get(key, 6): continue                       # too old to call "now"
        y0 = next((y for y in (base, base + 1) if y in r.index and y < r.index[-1]), None)
        out.append((key, iso, y0, np.nan if y0 is None else r[y0], int(r.index[-1]), r.iloc[-1]))
    return pd.DataFrame(out, columns=COLS).round(2)

def table(ix, read, state):
    """Every measure for every scored country, in one long table. WLD is the World Bank's own total for the world."""
    t = [read(f) for f in ("solutions_vdem.csv", "solutions_worldbank.csv") if (state / f).exists()]
    hand = lambda f, col, key, y, k=1.0, c=0.0: t.append((lambda d: pd.DataFrame(dict(key=key, iso=d.iso, y0=np.nan, v0=np.nan, y1=y, v1=c + k * d[col])))(read(f).dropna(subset=[col])))
    hand("organic.csv", "organic", "organic", 2020); hand("choice.csv", "choose", "choose", 2022); hand("choice.csv", "support", "support", 2022)
    hand("minds.csv", "no_child_obedience", "obey", 2022, -1, 100); hand("covid_orders.csv", "days", "covid", 2022)
    t = pd.concat(t); return t[t.iso.isin(ix) | (t.iso == "WLD")].drop_duplicates(["key", "iso"], keep="last")

def effect(A, x):
    """What would happen if these were added to the main scores as a fourth part? Ranks are used because the units differ."""
    r = A.rank(pct=True); side = {k: s for k, _, s, *_ in MEASURES}; rho = lambda a, b: round(float(a.corr(b, method="spearman")), 3)
    sol, pro = (r[[k for k in KEYS if side[k] == s and k in r]].mean(axis=1) for s in (1, -1)); d, v = x.D.rank(pct=True), x.V.rank(pct=True)
    return dict(all=int(A.notna().all(axis=1).sum()), D=rho((3 * d + pro) / 4, d), V=rho((3 * v + sol) / 4, v), pair=rho(sol, pro), pD=rho(pro, d), sV=rho(sol, v))

def build(x, read, state):
    """What the page needs: the world, the typical country, each country, and how each measure goes along with tyranny."""
    t = table(x.index, read, state); W = t[t.iso == "WLD"].set_index("key"); t = t[t.iso != "WLD"]; w = x["pop"]; A = t.pivot(index="iso", columns="key", values="v1").reindex(x.index); B = t.pivot(index="iso", columns="key", values="v0").reindex(x.index)
    mean = lambda s: float((s * w[s.index]).sum() / w[s.index].sum()); rows, each = [], {i: [None] * len(KEYS) for i in x.index}
    for n, (key, theme, side, src, top, lim) in enumerate(MEASURES):
        if key not in A or A[key].notna().sum() < 60: rows.append(None); continue
        a, b = A[key].dropna(), B[key].dropna() if key in B else pd.Series(dtype=float); q = t[t.key == key]; both = a.index.intersection(b.index); trend = lim is not None and w[both].sum() > .5 * w.sum()
        now = mean(a[both]) if trend else mean(a); was = mean(b[both]) if trend else None; own = key in W.index and pd.notna(W.v0[key])
        if own: now, was, trend = float(W.v1[key]), float(W.v0[key]), True                                                   # the source's own world total beats an average of the countries it lists
        if key == "organic": o = read("organic.csv"); now = 100 * o.hectares.sum() / FARMLAND                                  # share of all farmland, not an average of countries
        move = 0 if not trend or abs(now - was) < lim[0] else 1 if (now > was) == (side > 0) else -1
        rows.append(dict(k=key, n=int(len(a)), v=round(now, 2), was=None if was is None else round(was, 2), y0=int(W.y0[key] if own else q.y0.mode()[0]) if trend else None, y=int(W.y1[key] if own else q.y1.mode()[0]), mid=round(float(a.median()), 2),
                         move=move if trend else None, lim=lim, rho=round(float(a.corr(x.D[a.index], method="spearman")), 2), top=a.idxmax(), low=a.idxmin(), hi=round(float(a.max()), 2), lo=round(float(a.min()), 2)))
        for r in q.itertuples(): each[r.iso][n] = [round(float(r.v1), 3 if key == "organic" else 1), None if pd.isna(r.v0) else round(float(r.v0), 1), int(r.y1)]
    f = read("solutions_worldbank.csv") if (state / "solutions_worldbank.csv").exists() else pd.DataFrame(columns=COLS); farm = f[f.key == "farmers"].set_index("iso").v1; farmers = farm.get("WLD"); farm = farm.reindex(x.index)
    one = lambda f, c: read(f).drop_duplicates("iso").set_index("iso")[c].to_dict(); law, coin, trust, ty = one("homeschool.csv", "law"), one("crypto.csv", "rank"), one("trust.csv", "trust"), one("trust.csv", "year")
    more = {i: {k: v for k, v in dict(law=law.get(i), coin=coin.get(i), trust=[round(trust[i], 1), int(ty[i])] if i in trust else None, farm=None if pd.isna(farm[i]) else round(float(farm[i]), 1)).items() if v is not None} for i in x.index}
    d = read("defi.csv"); s, sd = stand(x, A)
    for i in more:
        if i in s.index: more[i]["sta"] = [round(float(s.solutions[i]), 1), round(float(s.problems[i]), 1), int(s.rs[i]), int(s.rp[i]), round(float(s.fit[i]), 1)]
    return dict(measures=rows, effect=effect(A, x), stand=sd, law={k: int(v) for k, v in pd.Series({i: law[i] for i in x.index if i in law}).value_counts().items()}, farm=None if farmers is None else round(float(farmers), 1),
                defi=[[r.day, round(r.usd / 1e9, 1)] for r in d.itertuples()]), {i: dict(sol=each[i], **more[i]) for i in x.index}, t.sort_values(["key", "iso"])

# ---------------------------------------------------------------- where each country stands
def standing(A):
    """On the average solution (or problem), what share of countries does this one have more of it than? Needs at least 8 of the 12 measures."""
    side = {k: s for k, _, s, *_ in MEASURES}; r = (A.rank() - .5) / A.notna().sum() * 100; out = {}
    for name, s in (("solutions", 1), ("problems", -1)):
        c = [k for k in KEYS if side[k] == s and k in r]; out[name] = r[c].mean(axis=1).where(r[c].notna().sum(axis=1) >= 8)
    return pd.DataFrame(out)

def stand(x, A):
    s = standing(A).dropna()
    if len(s) < 60: return s.iloc[:0], None                                             # too few countries to compare
    D = x.D[s.index]; V = x.V[s.index]; w = np.linalg.lstsq(np.c_[np.ones(len(s)), s.values], D.values, rcond=None)[0]
    own = standing(A.drop(columns=[k for k in ("property", "faith", "obey") if k in A])).dropna(); rho = lambda a, b: round(float(a.corr(b.reindex(a.index), method="spearman")), 2)
    s["rs"], s["rp"] = s.solutions.rank(ascending=False).astype(int), s.problems.rank(ascending=False).astype(int); s["fit"] = np.c_[np.ones(len(s)), s[["solutions", "problems"]].values] @ w
    corner = lambda m: [int(m.sum()), round(float(D[m].mean()), 1), round(float(V[m].mean()), 2)] if m.sum() else None
    return s, dict(n=len(s), rS=rho(s.solutions, D), rP=rho(s.problems, D), vS=rho(s.solutions, V), vP=rho(s.problems, V), clean=[rho(own.solutions, x.D), rho(own.problems, x.D)], r2=round(1 - float(((D - s.fit) ** 2).sum() / ((D - D.mean()) ** 2).sum()), 2),
                   good=corner((s.solutions >= 50) & (s.problems < 50)), bad=corner((s.solutions < 50) & (s.problems >= 50)))

# ---------------------------------------------------------------- does freedom follow morality?
# Mark Passio's claim, tested with the model in the ImmoralityScam paper: morality = 1 - aggression, and freedom = a + b x morality.
# Nothing that measures aggression here is also part of the freedom measure.
HARM = dict(corruption=("v2x_corr", 1, True), torture=("v2cltort_osp", 4, False), killing=("v2clkill_osp", 4, False), groups=("v2caviol_osp", 4, True))     # column, top of the scale, True where high means harm
FREE = ["v2x_clpol", "v2xcl_prpty", "v2xcl_dmove"]                  # speech, media, parties and groups; property; moving around the country

def morality_ratings(raw, base):
    raw = raw.assign(year=raw.year.astype(int)); y = int(raw.year.max()); out = []
    for t in (base, y):
        d = raw[raw.year == t].set_index("country_text_id"); q = pd.DataFrame({k: (100 - 100 * d[c] / m if bad else 100 * d[c] / m) for k, (c, m, bad) in HARM.items()}); q["free"] = 100 * d[FREE].mean(axis=1, skipna=False); out.append(q.astype(float).clip(0, 100).assign(year=t))
    return pd.concat(out).astype(float).round(2).astype(dict(year=int)).rename_axis("iso").reset_index()

def morality(x, read, state):
    """Three versions of morality: how officials behave, how ordinary people behave, and both. 100 means none of that harm."""
    r = read("morality.csv"); y0, y1 = int(r.year.min()), int(r.year.max()); a, b = (r[r.year == y].drop_duplicates("iso").set_index("iso").reindex(x.index) for y in (y1, y0)); wb = read("solutions_worldbank.csv"); g = lambda k: wb[wb.key == k].drop_duplicates("iso").set_index("iso").v1.reindex(x.index)
    logs = lambda v, lo, hi: 100 * (1 - (np.log(v.clip(lo, hi) / lo) / np.log(hi / lo))); m = pd.DataFrame(dict(corruption=a.corruption, torture=a.torture, killing=a.killing, homicide=logs(g("homicide"), .2, 50), groups=a.groups, slavery=logs(x.slav, .5, 104.6)))
    off, ppl = ["corruption", "torture", "killing"], ["homicide", "groups", "slavery"]; m["officials"], m["people"], m["all"] = (m[c].mean(axis=1, skipna=False) for c in (off, ppl, off + ppl)); m["free"] = a.free; inc = np.log(g("income")); rng = np.random.default_rng(11); res = {}
    def fit(u, v):
        k = u.notna() & v.notna(); u, v = u[k].values, v[k].values; s, c = np.polyfit(u, v, 1); tot = ((v - v.mean()) ** 2).sum(); z = (u * v).sum() / (u * u).sum(); cor = lambda p, q: float(np.corrcoef(p, q)[0, 1]); I = [rng.integers(0, len(u), len(u)) for _ in range(2000)]
        i = inc[k].values; h = np.isfinite(i); left = lambda t: t[h] - np.polyval(np.polyfit(i[h], t[h], 1), i[h])
        return dict(n=int(len(u)), r=round(cor(u, v), 2), ci=[round(float(t), 2) for t in np.quantile([cor(u[j], v[j]) for j in I], [.025, .975])], a=round(float(c), 1), b=round(float(s), 2), a_ci=[round(float(t)) for t in np.quantile([np.polyfit(u[j], v[j], 1)[1] for j in I], [.025, .975])],
                    line=round(1 - float(((v - c - s * u) ** 2).sum() / tot), 2), prop=round(1 - float(((v - z * u) ** 2).sum() / tot), 2), income=round(cor(left(u), left(v)), 2) if h.sum() > 60 else None)
    for k in ("officials", "people", "all"): res[k] = fit(m[k], m.free)
    one = {k: round(float(m[k].corr(m.free)), 2) for k in off + ppl}; asked = x.R.where(x.asked); d0, d1 = a[off].mean(axis=1, skipna=False) - b[off].mean(axis=1, skipna=False), a.free - b.free; k = d0.notna() & d1.notna(); big = k & (d0.abs() >= 5) & (d1.abs() >= 5)
    return m, dict(fits=res, parts=one, reject=[int(asked.notna().sum()), round(float(asked.corr(m.free)), 2)], change=dict(y0=y0, y1=y1, n=int(k.sum()), r=round(float(np.corrcoef(d0[k], d1[k])[0, 1]), 2), same=int((big & (d0 * d1 > 0)).sum()), other=int((big & (d0 * d1 < 0)).sum())))
