"""Rebuilds the forecasting models and their honest back-test from the raw public data.

    python pipeline/train.py --download
    python pipeline/train.py --ged ged261-csv.zip --vdem vdem.RData --pop owid-co2-data.csv

Rules that keep the back-test honest:
  1. Walk-forward: every test year is predicted by a model that only saw outcomes finished before that year began.
  2. Real publication lag: V-Dem for year Y is only used from March of Y+1.
  3. As-known-at-the-time: UCDP adds a perpetrator's smaller early events only after it once passes 25 deaths a year.
     Those events are hidden from the model until the month the threshold was crossed.
"""
import argparse, json, sys, zipfile, warnings
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss
sys.path.insert(0, str(Path(__file__).parent))
from spec import *
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]

def download(a):
    import re, tempfile, update as U
    t = Path(tempfile.mkdtemp()); n = max(int(x) for x in re.findall(r"ged(\d{3})-csv\.zip", U.get(U.UCDP).decode("utf-8", "ignore")))
    for k, f, u in (("ged", "ged.zip", f"{U.UCDP}ged/ged{n}-csv.zip"), ("vdem", "vdem.RData", U.VDEM + "data/vdem.RData"), ("pop", "pop.csv", "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv")):
        (t / f).write_bytes(U.get(u, timeout=600)); setattr(a, k, str(t / f))

def load(a):
    import pyreadr
    v = tidy_vdem(next(iter(pyreadr.read_r(a.vdem).values())))
    if str(a.ged).endswith(".zip"):
        z = zipfile.ZipFile(a.ged); g = read_ged(z.open([n for n in z.namelist() if n.endswith(".csv")][0]))
    else: g = read_ged(a.ged)
    p = pd.read_csv(a.pop, usecols=["iso_code", "year", "population"]).dropna()
    return v, g, p

def panel(v, g, p):
    g = g.sort_values("m"); g["cum"] = g.groupby(["dyad_new_id", "year"]).best.cumsum()
    g["known"] = g.dyad_new_id.map(g[g.cum >= 25].groupby("dyad_new_id").m.min()).fillna(10**9)
    s = state_killings(g)
    A = {k: x[["m", "best", "known"]].values for k, x in s.groupby("gw")}
    L = {k: x[["m", "best", "known"]].values for k, x in g.groupby("country_id")}
    nil = np.zeros((0, 3))
    def tot(D, gw, a, b, asof=None):
        x = D.get(gw, nil); k = (x[:, 0] >= a) & (x[:, 0] <= b)
        if asof is not None: k &= x[:, 2] <= asof
        return x[k, 1].sum()
    pop = p.set_index(["iso_code", "year"]).population
    vi = v[(v.gw > 0) & ~v.country_text_id.isin(NOT_STATES)].dropna(subset=["v2clkill", "v2x_civlib"]).set_index(["gw", "year"])
    vi = vi[~vi.index.duplicated()]
    last = int(g.year.max()); rows = []
    for m in range(month(1991, 3), month(last - 1, 12) + 1, 3):
        y, mm = divmod(m, 12)
        for gw, r in vi.xs(y - 1, level="year").iterrows():
            rows.append((gw, r.country_text_id, m, y, mm + 1, tot(A, gw, m + 1, m + 12), tot(A, gw, m - 11, m, m),
                         tot(A, gw, m - 59, m - 12, m), tot(L, gw, m - 11, m, m), pop.get((r.country_text_id, y), np.nan),
                         r.v2clkill, r.v2x_civlib, r["T"]))
    d = pd.DataFrame(rows, columns="gw iso m year mm y12 o12 o60 l12 pop v2clkill v2x_civlib T".split()).dropna()
    d["Lo12"], d["Lo60"], d["Ll12"], d["lpop"] = np.log1p(d.o12), np.log1p(d.o60), np.log1p(d.l12), np.log(d["pop"])
    return d.reset_index(drop=True)

class Logit:
    def __init__(s, cols, C=1.0): s.cols, s.C = cols, C
    def fit(s, X, y):
        s.mu, s.sd = X[s.cols].mean(), X[s.cols].std()
        s.m = LogisticRegression(C=s.C, max_iter=5000).fit(((X[s.cols] - s.mu) / s.sd).values, y); return s
    def p(s, X): return s.m.predict_proba(((X[s.cols] - s.mu) / s.sd).values)[:, 1]
    def dump(s): return dict(features=s.cols, mean=[round(float(t), 6) for t in s.mu], sd=[round(float(t), 6) for t in s.sd],
                             coef=[round(float(t), 6) for t in s.m.coef_[0]], intercept=round(float(s.m.intercept_[0]), 6))

def walk(d, y, cols, years, cut, C=1.0):
    out = []
    for Y in years:
        tr, te = d[cut(d, Y)], d[d.year == Y]
        m = Logit(cols, C).fit(tr, y[tr.index]); out.append(te.assign(p=m.p(te), y=y[te.index].astype(int), base=y[tr.index].mean()))
    return pd.concat(out)

def self_correct(o, Y, years=5, half=.5):
    """How far off were our own forecasts over the last five years with known outcomes? Move halfway toward fixing that."""
    h = o[(o.year <= Y - 2) & (o.year > Y - 2 - years)]; l = np.log(h.p0 / (1 - h.p0)); lo, hi = -4., 4.
    for _ in range(60):
        mid = (lo + hi) / 2
        if sig(l + mid).sum() < h.y.sum(): lo = mid
        else: hi = mid
    return half * (lo + hi) / 2

def sig(z): return 1 / (1 + np.exp(-z))

def boot(o, key, n=400, seed=7):
    r = np.random.default_rng(seed); G = [x[["y", "p"]].values for _, x in o.groupby(key)]; a = []
    for _ in range(n):
        z = np.vstack([G[i] for i in r.integers(0, len(G), len(G))])
        if 0 < z[:, 0].sum() < len(z): a.append(roc_auc_score(z[:, 0], z[:, 1]))
    return [round(float(t), 3) for t in np.percentile(a, [2.5, 97.5])]

def report(o, key):
    q = np.array([0, .01, .03, .1, .2, .4, .6, .8, 1]); b = pd.cut(o.p, q, include_lowest=True)
    c = o.groupby(b, observed=True).agg(n=("y", "size"), predicted=("p", "mean"), happened=("y", "mean"))
    return dict(n=int(len(o)), positives=int(o.y.sum()), base_rate=round(float(o.y.mean()), 4), auc=round(float(roc_auc_score(o.y, o.p)), 3),
                auc_ci95=boot(o, key), avg_precision=round(float(average_precision_score(o.y, o.p)), 3), brier=round(float(brier_score_loss(o.y, o.p)), 4),
                brier_if_guessing_base_rate=round(float(brier_score_loss(o.y, o.base)), 4),
                calibration=[dict(n=int(r.n), predicted=round(float(r.predicted), 4), happened=round(float(r.happened), 4)) for r in c.itertuples()])

def main():
    ap = argparse.ArgumentParser(); [ap.add_argument("--" + k) for k in ("ged", "vdem", "pop")]
    ap.add_argument("--download", action="store_true"); ap.add_argument("--out", default=str(ROOT / "data")); a = ap.parse_args()
    if a.download: download(a)
    v, g, p = load(a); d = panel(v, g, p); last = int(d.year.max()); years = range(2004, last + 1)
    cut = lambda d, Y: d.m <= month(Y, 3) - 12
    val, mod = dict(), dict()
    for name, thr, cols in (("kill25", 25, KILL_X), ("kill100", 100, KILL_X), ("kill1000", 1000, MASS_X)):
        y = d.y12 >= thr; o = walk(d, y, cols, years, cut); val[name] = report(o, "gw")
        new = o[o.o12 < thr]; val[name]["new_outbreaks"] = dict(n=int(len(new)), positives=int(new.y.sum()), auc=round(float(roc_auc_score(new.y, new.p)), 3), auc_ci95=boot(new, "gw"))
        val[name]["governments"] = int(o[o.y == 1].gw.nunique()); mod[name] = Logit(cols).fit(d, y).dump()
        if thr == 25:
            dec = o[o.mm == 12].copy(); dec["rank"] = dec.groupby("year").p.rank(ascending=False)
            val[name]["top30_catch"] = round(float((dec[dec.y == 1]["rank"] <= 30).mean()), 3)
            val[name]["yearly"] = [dict(year=int(Y) + 1, predicted=round(float(x.p.sum()), 1), happened=int(x.y.sum())) for Y, x in dec.groupby("year")]
            val[name]["simple_rule_brier"] = round(float(brier_score_loss(o.y, (o.o12 >= 25).astype(int))), 4)
            r = np.random.default_rng(11); idx = [x.index.values for _, x in d.groupby("gw")]; B = []
            for _ in range(120):                       # resample whole countries -> honest coefficient uncertainty
                k = np.concatenate([idx[i] for i in r.integers(0, len(idx), len(idx))]); z = d.loc[k]
                f = LogisticRegression(C=1, max_iter=5000).fit(((z[cols] - d[cols].mean()) / d[cols].std()).values, z.y12 >= 25)
                B.append([round(float(t), 4) for t in [f.intercept_[0], *f.coef_[0]]])
            mod[name]["bootstrap"] = B
    x = shift_features(v); x = x[~x.country_text_id.isin(NOT_STATES) & (x.year >= 1975)]; vl = int(v.year.max()); cut2 = lambda d, Y: d.year <= Y - 2
    for name, sign, cols in (("less_free", 1, WORSE_X), ("freer", -1, FREER_X)):
        z = x.dropna(subset=cols + ["y2"]).reset_index(drop=True); y = z.y2 * sign >= SHIFT_PTS; o = walk(z, y, cols, range(1990, vl - 1), cut2, C=.3)
        M = Logit(cols, .3).fit(z, y).dump()
        if name == "less_free":
            o["p0"] = o.p; L = np.log(o.p0 / (1 - o.p0))
            for Y in range(1995, vl - 1): k = o.year == Y; o.loc[k, "p"] = sig(L[k] + self_correct(o, Y))
            M["self_correction"] = round(float(self_correct(o, vl)), 4); M["intercept"] = round(M["intercept"] + M["self_correction"], 6)
        o["p"] = o.p.clip(upper=SHIFT_CAP); o = o[o.year >= 1995]; val[name] = report(o, "country_text_id"); mod[name] = M
        val[name]["yearly"] = [dict(year=int(Y) + 2, predicted=round(float(q.p.sum()), 1), happened=int(q.y.sum())) for Y, q in o[o.year >= 2004].groupby("year")]
    # Rummel's test: does state control in year t-1 predict a NEW state-led mass killing (1,000+) in year t?
    mk = pd.read_csv(ROOT / "data/state/mass_killings_1945_2014.csv"); w = v.assign(year=v.year + 1, T_noviolence=100 * (1 - (v.v2x_clpol + v.v2x_clpriv) / 2))
    q = mk.merge(w[["country_text_id", "year", "T", "T_noviolence"]], left_on=["iso", "year"], right_on=["country_text_id", "year"]).dropna()
    q = q[(q.year >= 1946) & ((q.ongoing == 0) | (q.start == 1))]; R = {}
    for k in ("T", "T_noviolence"):
        b = pd.cut(q[k], [0, 20, 40, 60, 80, 100.01], include_lowest=True); t = q.groupby(b, observed=True).start.agg(["size", "sum"])
        R[k] = dict(auc=round(float(roc_auc_score(q.start, q[k])), 3), bands=[dict(country_years=int(r["size"]), onsets=int(r["sum"]), per_1000=round(1000 * float(r["sum"] / r["size"]), 1)) for _, r in t.iterrows()])
    val["power_kills_1946_2014"] = R
    w = v[(v.year >= 1900) & ~v.country_text_id.isin(NOT_STATES)].groupby("year")["T"].mean(); val["world_control_1900_on"] = {int(k): round(float(t), 1) for k, t in w.items()}
    z = v[(v.year >= 1900) & v.v2svstterr.notna()]; k = z.v2svstterr.idxmin()       # has any country ever been recorded with no state at all?
    val["stateless"] = dict(country_years=int(len(z)), recorded=int((z.v2svstterr <= 0).sum()), lowest=round(float(z.v2svstterr.min()), 1), where=str(z.country_name[k]), year=int(z.year[k]))
    meta = dict(trained_through=label(month(last, 12) + 12), panel_rows=int(len(d)), test_years=f"{years[0]}-{last}", vdem_through=vl, ged_through=int(g.year.max()))
    out = Path(a.out); old = out / "model.json"
    if old.exists():                                   # a new model must earn its place
        prev = json.loads((out / "validation.json").read_text()); 
        if val["kill25"]["auc"] < prev["kill25"]["auc"] - .015 or val["kill25"]["brier"] > prev["kill25"]["brier"] * 1.15:
            print("New model is worse than the current one; keeping the current one."); return
    old.write_text(json.dumps(dict(meta=meta, **mod), indent=0)); (out / "validation.json").write_text(json.dumps(dict(meta=meta, **val), indent=1))
    print(json.dumps({k: {a: b for a, b in x.items() if a not in ("calibration", "yearly")} for k, x in val.items() if k != "world_control_1900_on"}, indent=1))

if __name__ == "__main__": main()
