"""Extra answers shown beside the scores: how well the sources agree, Maslow's steps, and how often the words are used. None of this changes a score."""
import numpy as np, pandas as pd

def rank_r(a, b):
    k = a.notna() & b.notna(); return int(k.sum()), round(float(a[k].corr(b[k], method="spearman")), 2)

def agreement(x, read):
    """For each input: how many countries both sources cover, and how well they agree. 1 means they put countries in exactly the same order, 0 means no link."""
    d = read("draft.csv"); d = d[d.second.notna() & d.level.notna() & d.iso.isin(x.index)]; s = read("crosschecks.csv").set_index("key")
    out = dict(killing=rank_r(x.K1, x.K2), repression=rank_r(x.C1, x.C2), labor=rank_r(x.S1, x.S2)); out = {k: dict(n=n, r=r) for k, (n, r) in out.items()}
    out["draft"] = dict(n=int(len(d)), same=int((d.disputed == 0).sum()))
    for k, r in s.iterrows(): out[k] = dict(n=int(r.n), r=round(float(r.r), 2))                # checked once by hand against files the site does not download
    return out

STEPS = ["food", "safety", "belonging", "choice", "authority"]
def ladder(x, read):
    """Maslow's steps with one measure each, 0 to 100. The last one is the share that rejects authority, which is already part of the voluntaryism score."""
    w = read("solutions_worldbank.csv"); h = w[w.key == "hunger"].set_index("iso").v1; c = read("choice.csv").drop_duplicates("iso").set_index("iso")
    t = pd.DataFrame(dict(food=100 - h.reindex(x.index), safety=100 - x.K, belonging=c.support.reindex(x.index), choice=c.choose.reindex(x.index), authority=x.R)); pop = x["pop"]
    mean = lambda s: float((s.dropna() * pop[s.dropna().index]).sum() / pop[s.dropna().index].sum()); world = [mean(t[k]) for k in STEPS]
    if "WLD" in h.index: world[0] = 100 - float(h["WLD"])                                       # the World Bank's own world total
    low = t[STEPS[:4]].mean(axis=1, skipna=False); a = t.authority.where(x.asked); n, r = rank_r(low, a); k = low.notna() & a.notna()
    return dict(world=[round(v, 1) for v in world], n=n, r=r, met=int((k & (low >= 75)).sum()), met_max=round(float(a[k & (low >= 75)].max()), 1) if (k & (low >= 75)).any() else None), {i: [None if pd.isna(v) else round(float(v), 1) for v in t.loc[i, STEPS]] for i in x.index}

def words(read, state):
    """Uses per billion words in English books, and readers of the Wikipedia page once the site has fetched them."""
    d = read("words.csv"); out = dict(books={w: [[int(y), round(float(v), 2)] for y, v in zip(q.year, q.per_billion)] for w, q in d.sort_values("year").groupby("word")})
    if (state / "views.csv").exists():
        v = read("views.csv").sort_values("month"); v = v[v.views > 0]
        if len(v) >= 24: out["views"] = dict(first=[str(v.month.iloc[0]), int(round(v.views.head(12).mean()))], last=[str(v.month.iloc[-1]), int(round(v.views.tail(12).mean()))])
    return out
