"""Parse the Reinhart-Rogoff country pages (fig_16.2 workbook) into one long table."""
import glob, os, warnings
import numpy as np, pandas as pd, openpyxl
warnings.filterwarnings('ignore')
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..'))
F=glob.glob(ROOT+'/reinhart-rogoff-this-time-is-different/chapter_16/fig_16.2_*')[0]
OFF=dict(indep=11,gold=0,deprec=1,debase=2,infl=3,cur_crisis=4,infl_crisis=5,stock=6,dom_def=7,ext_def=8,bank=9)
def num(x):
    try: return float(x)
    except (TypeError,ValueError): return np.nan
def load_rr():
    wb=openpyxl.load_workbook(F,read_only=True,data_only=True); out=[]
    for sh in ['A_C','D_F','G_M','N_S','T_Z']:
        rows=[list(r) for r in wb[sh].iter_rows(min_row=1,max_row=240,values_only=True)]
        hdr=rows[5]; names=rows[1]
        starts=[j for j,c in enumerate(hdr) if isinstance(c,str) and c.strip().startswith('Gold')]
        for s in starts:
            nm=None
            for j in range(s,s+3):
                if j<len(names) and isinstance(names[j],str) and names[j].strip(): nm=names[j].strip(); break
            if not nm: continue
            for r in rows[8:]:
                y=r[1] if len(r)>1 else None
                if not (isinstance(y,(int,float)) and 1790<y<2020): continue
                d=dict(country=nm,year=int(y))
                for k,o in OFF.items(): d[k]=num(r[s+o]) if s+o<len(r) else np.nan
                out.append(d)
    d=pd.DataFrame(out)
    ind=d.groupby('country').indep.agg(lambda x:x.dropna().iloc[0] if x.notna().any() else np.nan)
    d['indep']=d.country.map(ind).fillna(1800).clip(lower=1800)
    d['insample']=d.year>=d.indep
    return d
if __name__=='__main__':
    d=load_rr(); print(d.shape, d.country.nunique(), d.year.min(), d.year.max())
    print(sorted(d.country.unique()))
    for k in ['cur_crisis','infl_crisis','stock','dom_def','ext_def','bank']:
        print(k,'values',sorted(d[k].dropna().unique())[:8],'non-null',d[k].notna().sum(),'flag=1:',int((d[k]>=1).sum()))
    print(d.groupby('year').country.nunique().loc[[1800,1850,1900,1950,2000,2008,2010,2014]].to_dict())
    last=d[d.ext_def.notna()].groupby('country').year.max(); print(last.value_counts().head())
