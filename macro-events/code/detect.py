import pandas as pd, numpy as np
from prep import load
def episodes(flag, d, nmin, gap=2):
    f=d[flag]; c=f.groupby('year').country.nunique()
    yrs=sorted(int(y) for y,n in c.items() if n>=nmin)
    eps=[]
    for y in yrs:
        if eps and y-eps[-1][1]<=gap: eps[-1][1]=y
        else: eps.append([y,y])
    out=[]
    for s,e in eps:
        sub=f[(f.year>=s-1)&(f.year<=e)]
        cs=sorted(sub.country.unique())
        # onset: first year in [s-1,e] with >=2 flagged countries
        cnt=sub.groupby('year').country.nunique()
        on=int(min([y for y,n in cnt.items() if n>=2] or [s]))
        out.append(dict(start=on,end=e,countries=cs,n=len(cs),peak_year=int(cnt.idxmax())))
    return out
def build(d):
    g=d.groupby('country')
    d['eq2']=g.eq_real.transform(lambda x:((1+x/100)*(1+x.shift()/100)-1)*100)
    d['hp2']=g.hp_chg.transform(lambda x:((1+x/100)*(1+x.shift()/100)-1)*100)
    F={'BANK':(d.crisisJST==1,3),'OUTPUT':(d.gr<=-2,6),'INFL':(d.infl>=10,5),'DEFL':(d.infl<=-5,4),
       'EQUITY':(d.eq2<=-35,4),'HOUSING':(d.hp2<=-15,3),'RATE':(d.stir_chg>=3,4),'FX':(d.fx_chg>=20,5)}
    res={k:episodes(f,d,n) for k,(f,n) in F.items()}
    return res
if __name__=='__main__':
    d=load(); r=build(d)
    for k,v in r.items():
        print('\n==',k)
        for e in v: print(e['start'],e['end'],e['n'],','.join(c[:3] for c in e['countries']))
