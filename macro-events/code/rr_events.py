"""Event detection on the Reinhart-Rogoff country panel, using RR's crisis definitions."""
import os, numpy as np, pandas as pd
from detect import episodes
from rr_panel import load_rr, ROOT
LASTR=2014
MAP={'Austria-(Austro-Hungarian Empire)':'Austria','Ghana (Gold Coast)':'Ghana',"Cote D'Ivoire":"Côte d'Ivoire",'Hong Kong':'China, Hong Kong SAR','Korea':'Republic of Korea','Myanmar/Burma':'Myanmar','Nigeria (Lagos)':'Nigeria','Russia':'Russian Federation','Sri Lanka (Ceylon)':'Sri Lanka','Taiwan':'Taiwan, Province of China','Thailand or Siam':'Thailand','Bolivia':'Bolivia (Plurinational State of)','Venezuela':'Venezuela (Bolivarian Republic of)'}
# type: (series used, onset-based?, min countries, merge gap)
SPEC={'DEFAULT_EXT':('ext_def',True,4,3),'DEFAULT_DOM':('dom_def',True,3,2),'BANK':('bank',True,6,2),
      'INFL':('infl_crisis',True,7,2),'FX':('cur_crisis',True,8,2),'EQUITY':('stock',False,8,1)}
def runs_end(s,start):
    """last year of the run of 1s that contains/starts at `start`"""
    y=start
    while y+1 in s.index and s[y+1]>=1: y+=1
    return y
def build_rr():
    d=load_rr().sort_values(['country','year']).reset_index(drop=True)
    for k in ['ext_def','dom_def','bank','infl_crisis','cur_crisis']:
        prev=d.groupby('country')[k].shift().fillna(0); d[k+'_on']=((d[k]>=1)&(prev<1))
    d['stock_on']=d.stock>=1
    m=pd.read_excel(ROOT+'/maddison-project-database-2023/mpd2023_web.xlsx',sheet_name='Full data')
    gdp={c:g.dropna(subset=['gdppc']).set_index('year').gdppc for c,g in m.groupby('country')}
    def G(c): return gdp.get(MAP.get(c,c))
    ev=[]
    for t,(k,onset,n,gap) in SPEC.items():
        flag=d[k+'_on'] if onset or k=='stock' else d[k]>=1
        flag=d['stock_on'] if k=='stock' else d[k+'_on']
        for e in episodes(flag.astype(bool),d,n,gap):
            e.update(type=t,scope='Global (Reinhart-Rogoff, 69 countries)',source='Reinhart-Rogoff country pages (fig_16.2)'); ev.append(e)
    S=lambda c,k: d[d.country==c].set_index('year')[k]
    for e in ev:
        t,on,end=e['type'],e['start'],e['end']; out=[]; cens=0
        for c in e['countries']:
            if t in('DEFAULT_EXT','DEFAULT_DOM'):
                s=S(c,'ext_def' if t=='DEFAULT_EXT' else 'dom_def'); st=[y for y in range(on-1,end+1) if y in s.index and s[y]>=1 and (y-1 not in s.index or s[y-1]<1)]
                if not st: continue
                last=runs_end(s,st[0]); ce=last>=LASTR
                out.append(max(last-end,0)); cens+=int(ce)
            elif t in('INFL','FX'):
                col='infl' if t=='INFL' else 'deprec'; s=S(c,col); thr=10 if t=='INFL' else 5
                yy=[y for y in range(end,LASTR+1) if y in s.index and pd.notna(s[y]) and s[y]<thr]
                if s.loc[end:].dropna().empty: continue
                if yy: out.append(yy[0]-end)
                else: out.append(LASTR-end); cens+=1
            else:  # BANK, EQUITY: GDP-based tail
                g=G(c)
                if g is None: continue
                pre=g[[y for y in (on-2,on-1) if y in g.index]].max()
                if pd.isna(pre): continue
                dip=[y for y in range(on,min(end+3,LASTR)+1) if y in g.index and g[y]<pre]
                if not dip: out.append(0); continue
                r=[y for y in range(dip[0],LASTR+1) if y in g.index and g[y]>=pre]
                if r: out.append(max(r[0]-end,0))
                else: out.append(LASTR-end); cens+=1
        e['tail_n']=len(out); e['tail_cens']=cens
        if out: e.update(tail_med=float(np.median(out)),tail_p75=float(np.percentile(out,75)),tail_max=int(max(out)))
        else: e.update(tail_med=None,tail_p75=None,tail_max=None)
        # GDP metrics from Maddison for all RR events
        rec=[]; loss=[]; gc=0
        for c in e['countries']:
            g=G(c)
            if g is None: continue
            pre=g[[y for y in (on-2,on-1) if y in g.index]].max()
            if pd.isna(pre): continue
            win=g.loc[on:min(on+12,LASTR)]
            if win.empty: continue
            loss.append((win.min()/pre-1)*100)
            dip=[y for y in range(on,min(end+3,LASTR)+1) if y in g.index and g[y]<pre]
            if not dip: rec.append(0); continue
            r=[y for y in range(dip[0],LASTR+1) if y in g.index and g[y]>=pre]
            if r: rec.append(r[0]-on)
            else: rec.append(LASTR-on); gc+=1
        e['gdp_rec']=float(np.median(rec)) if rec else None; e['gdp_loss']=float(np.median(loss)) if loss else None
        e['gdp_cens']=gc; e['gdp_n']=len(rec)
        e['start_date']=str(e['start']); e['end_date']=str(e['end'])
    return ev,d
if __name__=='__main__':
    ev,d=build_rr()
    for e in sorted(ev,key=lambda e:(e['start'],e['type'])):
        print(f"{e['type']:12s}{e['start']}-{e['end']} n={e['n']:2d} tail={e['tail_med']} p75={e['tail_p75']} max={e['tail_max']} cens={e['tail_cens']}/{e['tail_n']} gdp_rec={e['gdp_rec']} loss={None if e['gdp_loss'] is None else round(e['gdp_loss'],1)} | {','.join(c[:4] for c in e['countries'][:9])}")
