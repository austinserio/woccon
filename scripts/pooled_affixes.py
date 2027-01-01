#!/usr/bin/env python3
"""Do Lawson's words end or open like the Catawba part their meaning calls for, more than luck would give?

    python scripts/pooled_affixes.py

dissect_words.py --grammar judges a word at a time. This pools the words: for every prefix and ending in affix_ideas.json it asks whether the words
whose meaning could carry it look more like it than the others do, then hands the lists out at random 4,000 times. Written Dec 31, 2026, after the first
result of the other check was known, so what it turns up is a place to look and no more.
"""
import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dissect_words as d  # noqa: E402
from woccon_reconstruction import evidence as ev, lawson_spelling as ls, word_parts as wp  # noqa: E402

L=wp.lawson(); names=list(L); gloss=[L[k][1] for k in names]; unread={ev.bare(f) for f,_ in wp.unexplained()}
opn=np.array([k in unread for k in names]); words=[ls.letters(k) for k in names]; base=ls.pairs(); keys={}
W=d.Words(words,[keys.setdefault(w if any(r[0]==w for r in base) else '',ls.learn([r for r in base if r[0]!=w])) for w in words]); size=W.n
ends=np.array([len(w) for w in words]); AF=ev.read(d.AFFIXES); by=collections.defaultdict(list)
for r,a,f in d.affixes(): by[r].append((a['id'],a['side'],f))
G={}; form={}
for r,g in d.lay(W,set(by)):
    for i,side,f in by[r]:
        v=np.array([max(g[k,j,ends[k]] for j in range(1,ends[k])) if side=='ending' else max(g[k,0,j] for j in range(1,ends[k])) for k in range(len(words))])
        if i in G: form[i]=[f if x>y else z for x,y,z in zip(v,G[i],form[i])]; G[i]=np.maximum(G[i],v)
        else: G[i]=v; form[i]=[f]*len(words)
ids=list(G); X=np.stack([np.clip(G[i],-3,None) for i in ids],1); X-=X.mean(1,keepdims=True)      # a word that fits everything gets no credit
Y=np.array([[i in AF['meanings'][g] for i in ids] for g in gloss],float)
rng=np.random.default_rng(1709); print(len(ids),'parts readable of',len(AF['affixes']))
for nm,rows in(('all',np.arange(len(words))),('explained',np.flatnonzero(~opn)),('unexplained',np.flatnonzero(opn))):
    x,y=X[rows],Y[rows]; x=x-x.mean(0); s=np.sqrt((x**2).mean(0))+1e-9; x=x/s
    f=lambda y:(x*y).sum(0)/np.sqrt(np.maximum(y.sum(0),1))
    t=f(y); sh=np.array([f(y[rng.permutation(len(rows))]) for _ in range(4000)])
    tot=(x*y).sum(); st=np.array([(x*y[rng.permutation(len(rows))]).sum() for _ in range(4000)])
    print(f'\n{nm}: {len(rows)} words. overall {tot:.1f}, shuffles {st.mean():.1f}±{st.std():.1f}, as good {(st>=tot).mean():.3f}; best part {t.max():.2f}, as good {(sh.max(1)>=t.max()).mean():.3f}')
    for k in np.argsort(-t)[:9]:
        w=[rows[q] for q in np.argsort(-x[:,k]*y[:,k]) if y[q,k]][:6]
        print(f'  {ids[k]:10} {t[k]:5.2f} p={(sh[:,k]>=t[k]).mean():.3f} n={int(y[:,k].sum())}:',', '.join(f"{names[q]} ‘{gloss[q][:16]}’ {G[ids[k]][q]:+.1f}" for q in w))
