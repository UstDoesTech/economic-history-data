import pandas as pd, numpy as np
from prep import load
from detect import episodes
import os
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..'))
FR=ROOT+'/fred-alfred-macro-series/fred/'
OUT=ROOT+'/macro-events/'
d=load(); LAST=int(d.year.max()); g=d.groupby('country')
d['eq2']=g.eq_real.transform(lambda x:((1+x/100)*(1+x.shift()/100)-1)*100)
d['hp2']=g.hp_chg.transform(lambda x:((1+x/100)*(1+x.shift()/100)-1)*100)
d['eqidx']=g.eq_real.transform(lambda x:(1+x.fillna(0)/100).cumprod()); d.loc[d.eq_real.isna(),'eqidx']=np.nan
SPEC={'BANK':(d.crisisJST==1,3,2),'OUTPUT':(d.gr<=-2,6,2),'INFL':(d.infl>=10,5,2),'DEFL':(d.infl<=-5,4,2),
 'EQUITY':(d.eq2<=-35,4,2),'HOUSING':(d.hp2<=-15,3,3),'RATE':(d.stir_chg>=3,4,2),'FX':(d.fx_chg>=20,5,2)}
PRIO=['CURVE','RATE','HOUSING','EQUITY','BANK','FX','INFL','DEFAULT_EXT','DEFAULT_DOM','OUTPUT','DEFL']
ev=[]
for t,(f,n,gap) in SPEC.items():
    for e in episodes(f,d,n,gap): e.update(type=t,scope='Global (JST, 18 economies)',source='JST R6'); ev.append(e)
# synchronised post-war recessions not already caught
for e in episodes((d.gr<0)&(d.year>1946),d,10,2):
    if not any(o['type']=='OUTPUT' and o['start']-1<=e['end'] and e['start']<=o['end']+1 for o in ev):
        e.update(type='OUTPUT',scope='Global (JST, 18 economies)',source='JST R6'); ev.append(e)
def S(c,col): return d[d.country==c].set_index('year')[col]
def first(s,start,cond):
    for y in range(start,LAST+1):
        if y in s.index and pd.notna(s[y]) and cond(s[y]): return y
def tail_for(e):
    t,on,end=e['type'],e['start'],e['end']; out=[]; cens=0
    for c in e['countries']:
        if t=='BANK':
            s=S(c,'rloans'); w=[y for y in range(on-1,end+4) if y in s.index and pd.notna(s[y])]
            ok=bool(w)
            if ok:
                pk=max(s[y] for y in w); py=[y for y in w if s[y]==pk][0]
                dip=[y for y in range(py+1,min(end+8,LAST)+1) if y in s.index and pd.notna(s[y]) and s[y]<pk]
                r=(first(s,dip[0],lambda v:v>=pk) if dip else max(end,py))
        elif t=='OUTPUT': s=S(c,'gdppc'); lvl=s[[y for y in (on-2,on-1) if y in s.index]].max(); ok=not pd.isna(lvl); r=first(s,end,lambda v:v>=lvl) if ok else None
        elif t=='EQUITY': s=S(c,'eqidx'); lvl=s.get(on-1,np.nan); ok=not pd.isna(lvl); r=first(s,end,lambda v:v>=lvl) if ok else None
        elif t=='HOUSING': s=S(c,'rhp'); lvl=s.get(on-1,np.nan); ok=not pd.isna(lvl); r=first(s,end,lambda v:v>=lvl) if ok else None
        elif t=='DEFL': s=S(c,'infl'); ok=not s.loc[end:].dropna().empty; r=first(s,end,lambda v:v>=0)
        elif t=='INFL': s=S(c,'infl'); ok=not s.loc[end:].dropna().empty; r=first(s,end,lambda v:v<5)
        elif t=='FX': s=S(c,'fx_chg'); ok=not s.loc[end:].dropna().empty; r=first(s,end,lambda v:v<5)
        elif t=='RATE': s=S(c,'stir'); lvl=s.get(on-1,np.nan); ok=not pd.isna(lvl); r=first(s,end,lambda v:v<=lvl+1) if ok else None
        if not ok: continue
        if r is None: cens+=1; out.append(LAST-end)
        else: out.append(max(r-end,0))
    if not out: return dict(tail_med=None,tail_p75=None,tail_max=None,tail_n=0,tail_cens=0)
    return dict(tail_med=float(np.median(out)),tail_p75=float(np.percentile(out,75)),tail_max=int(max(out)),tail_n=len(out),tail_cens=cens)
def gdp_tail(e):
    on=e['start']; rec=[]; loss=[]; cens=0
    for c in e['countries']:
        s=S(c,'gdppc'); pre=s[[y for y in (on-2,on-1) if y in s.index]].max()
        if pd.isna(pre): continue
        loss.append((s.loc[on:min(on+12,LAST)].min()/pre-1)*100)
        dip=[y for y in range(on,min(e['end']+3,LAST)+1) if y in s.index and pd.notna(s[y]) and s[y]<pre]
        if not dip: rec.append(0); continue
        r=None
        for y in range(dip[0],LAST+1):
            if y in s.index and pd.notna(s[y]) and s[y]>=pre: r=y; break
        if r is None: cens+=1; rec.append(LAST-on)
        else: rec.append(r-on)
    return (float(np.median(rec)),float(np.median(loss)),cens,len(rec)) if rec else (None,None,0,0)
for e in ev:
    e.update(tail_for(e)); a,b,gc,gn=gdp_tail(e); e['gdp_rec']=a; e['gdp_loss']=b; e['gdp_cens']=gc; e['gdp_n']=gn
    if gn and gc==gn: e['gdp_rec']=None
    if e['tail_n'] and e['tail_cens']==e['tail_n']: e['tail_med']=e['tail_p75']=e['tail_max']=None
    e['start_date']=str(e['start']); e['end_date']=str(e['end'])
for e in ev: e['last']=LAST
# ---- Reinhart-Rogoff layer (their crisis definitions, 69 countries)
from rr_events import build_rr, LASTR
rr_ev,_=build_rr()
for e in rr_ev:
    e['last']=LASTR
    if e['end']>=LASTR: e['tail_med']=e['tail_p75']=e['tail_max']=None
    if e['tail_n'] and e['tail_cens']==e['tail_n']: e['tail_med']=e['tail_p75']=e['tail_max']=None
    if e['gdp_n'] and e['gdp_cens']==e['gdp_n']: e['gdp_rec']=None
ev+=rr_ev
# ---- US layer from FRED
def m(sid): x=pd.read_csv(FR+sid+'.csv',parse_dates=['observation_date']); x[sid]=pd.to_numeric(x[sid],errors='coerce'); x=x.dropna(); return x.set_index('observation_date')[sid]
un=m('UNRATE'); gdp=m('GDPC1'); rec=m('USREC'); cpi=m('CPIAUCSL'); dff=m('DFF').resample('MS').mean(); curve=m('T10Y2Y')
def yrs(a,b): return (b.year-a.year)+(b.month-a.month)/12
def unemp_tail(end,start):
    pre=un[:start].iloc[-1]; r=un[end:][un[end:]<=pre+1.0]
    return (yrs(end,r.index[0]),False) if len(r) else (yrs(end,un.index[-1]),True)
def gdp_rec(start,end):
    pk=gdp[start-pd.DateOffset(months=12):start].max(); after=gdp[start:]; r=after[(after>=pk)&(after.index>end)]
    return (yrs(end,r.index[0]),False) if len(r) else (yrs(end,gdp.index[-1]),True)
r=rec.copy(); grp=(r!=r.shift()).cumsum(); us=[]
for _,x in r[r==1].groupby(grp[r==1]):
    st,en=x.index[0],x.index[-1]
    if st<pd.Timestamp('1948-01-01'): continue
    ut,uc=unemp_tail(en,st); gt,gc=gdp_rec(st,en)
    us.append(dict(type='OUTPUT',scope='US (FRED / NBER)',source='FRED USREC, UNRATE, GDPC1',start=st.year,end=en.year,start_date=st.strftime('%Y-%m'),end_date=en.strftime('%Y-%m'),
      countries=['USA'],n=1,tail_med=round(ut,2),tail_p75=None,tail_max=None,tail_n=1,tail_cens=int(uc),gdp_rec=round(gt,2),gdp_loss=None,
      acute_months=len(x),tail_metric='years after NBER trough until unemployment is back within 1 pt of its rate when the recession began'))
# inversions
inv=curve[curve<0]; eps=[]
for t,v in inv.items():
    if eps and (t-eps[-1][1]).days<=120: eps[-1][1]=t; eps[-1][2]+=1
    else: eps.append([t,t,1])
for st,en,nd in eps:
    if nd<20: continue
    after=[(a,b) for a,b in [(x['start_date'],x['end_date']) for x in us]]
    nxt=[x for x in us if pd.Timestamp(x['start_date'])>=st and pd.Timestamp(x['start_date'])<=en+pd.DateOffset(months=24)]
    tl=0.0; 
    if nxt: tl=round(yrs(en,pd.Timestamp(nxt[0]['end_date'])),2)
    us.append(dict(type='CURVE',scope='US (FRED / NBER)',source='FRED T10Y2Y, USREC',start=st.year,end=en.year,start_date=st.strftime('%Y-%m'),end_date=en.strftime('%Y-%m'),
      countries=['USA'],n=1,tail_med=tl,tail_p75=None,tail_max=None,tail_n=1,tail_cens=0,gdp_rec=None,gdp_loss=None,acute_months=int(round((en-st).days/30.4)),
      tail_metric='years after the curve un-inverts until the end of the NBER recession it preceded (0 if none followed within 24 months)'))
# 2021-23 inflation and 2022-24 tightening
yoy=(cpi/cpi.shift(12)-1)*100; hi=yoy[yoy>=5]; hi=hi[hi.index>='2020-01-01']
st,en=hi.index[0],hi.index[-1]; lo=yoy[en:][yoy[en:]<3]
tl,cn=(yrs(en,lo.index[0]),0) if len(lo) else (yrs(en,yoy.index[-1]),1)
us.append(dict(type='INFL',scope='US (FRED / NBER)',source='FRED CPIAUCSL',start=st.year,end=en.year,start_date=st.strftime('%Y-%m'),end_date=en.strftime('%Y-%m'),countries=['USA'],n=1,
  tail_med=round(tl,2),tail_p75=None,tail_max=None,tail_n=1,tail_cens=cn,gdp_rec=None,gdp_loss=None,acute_months=int(round((en-st).days/30.4)),tail_metric='years after CPI inflation drops below 5% until it is below 3%'))
d22=dff['2021-12-01':]; peak=d22.idxmax(); st2=d22[d22.diff()>0.25].index[0]
base=dff['2021-06-01':'2021-12-01'].mean(); back=dff[peak:][dff[peak:]<=base+1]
tl2,cn2=(yrs(peak,back.index[0]),0) if len(back) else (yrs(peak,dff.index[-1]),1)
us.append(dict(type='RATE',scope='US (FRED / NBER)',source='FRED DFF',start=st2.year,end=peak.year,start_date=st2.strftime('%Y-%m'),end_date=peak.strftime('%Y-%m'),countries=['USA'],n=1,
  tail_med=round(tl2,2),tail_p75=None,tail_max=None,tail_n=1,tail_cens=cn2,gdp_rec=None,gdp_loss=None,acute_months=int(round((peak-st2).days/30.4)),tail_metric='years after the policy-rate peak until the fed funds rate is within 1 pt of its pre-hike level'))
ev+=us
# ZLB / US unemployment overlay on JST events with USA
for e in ev:
    if e['source']=='JST R6' and 'USA' in e['countries'] and e['start']>=1950:
        s=pd.Timestamp(f"{e['start']}-01-01"); en=pd.Timestamp(f"{min(e['end'],un.index[-1].year)}-12-01")
        e['us_unemp_tail'],_c=unemp_tail(en,s); e['us_unemp_tail']=round(e['us_unemp_tail'],2); e['us_unemp_cens']=_c
ev.sort(key=lambda e:(e['start'],PRIO.index(e['type'])))
seen={}
for e in ev:
    k=f"{'R' if 'Reinhart' in e['scope'] else 'E'}{e['start']}_{e['type']}"; seen[k]=seen.get(k,0)+1
    e['id']=k if seen[k]==1 else k+f"_{e['scope'][:2].upper()}"
    if e['scope'].startswith('US') and not e['id'].endswith('_US'): e['id']+='_US'
def ov(a,b):
    s=set(a['countries'])&set(b['countries']); return len(s)/min(len(a['countries']),len(b['countries']))
for e in ev: e['down']=[]; e['up']=[]
for a in ev:
    for b in ev:
        if a is b or a['type']==b['type']: continue
        if a['scope']!=b['scope'] and not (a['scope'][:2]=='US' and 'JST' in b['scope']) and not (b['scope'][:2]=='US' and 'JST' in a['scope']): continue
        lag=b['start']-a['start']
        if lag<0 or lag>2: continue
        if lag==0 and PRIO.index(a['type'])>=PRIO.index(b['type']): continue
        if a['scope'][:2]=='US' and b['scope'][:2]=='US' and a['type']!='CURVE': continue
        both=len(set(a['countries'])&set(b['countries']))
        if ov(a,b)>=0.5 and (both>=3 or a['scope'][:2]=='US' or b['scope'][:2]=='US'): a['down'].append(b['id']); b['up'].append(a['id'])
import pickle
for e in ev: pass
for e in []: print(f"{e['id']:18s}{e['scope'][:2]} {e['start_date']}..{e['end_date']} n={e['n']:2d} tail={e['tail_med']} cens={e['tail_cens']}/{e['tail_n']} gdp_rec={e['gdp_rec']} us_un={e.get('us_unemp_tail')} down={e['down']} up={len(e['up'])}")

# ---------------- output stage
NAMES={"E1873_BANK":"Panic of 1873","E1874_DEFL":"Long Depression deflation, first wave","E1875_OUTPUT":"Mid-1870s output contraction","E1878_DEFL":"Late-1870s deflation","E1883_DEFL":"1880s gold-standard deflation","E1890_BANK":"Baring crisis","E1892_DEFL":"1890s deflation","E1893_BANK":"Panic of 1893","E1907_BANK":"Panic of 1907","E1913_HOUSING":"WWI-era real house-price erosion","E1914_OUTPUT":"World War I output collapse","E1915_INFL":"World War I inflation","E1918_EQUITY":"Post-WWI equity bust","E1919_FX":"Post-WWI currency depreciation against the dollar","E1920_BANK":"Post-WWI banking crises","E1920_OUTPUT":"1920-21 post-war depression","E1921_DEFL":"Post-WWI deflation","E1922_FX":"Early-1920s currency collapses","E1923_INFL":"1923-24 inflation (German hyperinflation, franc depreciation)","E1929_OUTPUT":"Great Depression","E1930_HOUSING":"Great Depression house-price fall","E1930_EQUITY":"Great Depression equity crash","E1930_BANK":"Great Depression banking crises","E1930_FX":"Gold-standard exits and devaluations, 1930-32","E1930_DEFL":"Great Depression deflation","E1937_HOUSING":"Late-1930s and WWII real house-price erosion","E1939_INFL":"World War II and post-war inflation","E1940_OUTPUT":"World War II output collapse","E1945_HOUSING":"Post-war house-price collapse (France, Japan, Netherlands)","E1945_FX":"Post-WWII currency depreciation","E1947_EQUITY":"Post-war European equity slump","E1948_FX":"1949 devaluation wave","E1950_HOUSING":"Early-1950s real house-price fall","E1950_INFL":"Korean War inflation","E1973_RATE":"1970s interest-rate shocks and Volcker tightening","E1973_INFL":"Great Inflation","E1974_EQUITY":"1973-74 bear market","E1974_OUTPUT":"1974-75 recession","E1975_HOUSING":"Mid-1970s house-price fall","E1980_HOUSING":"Early-1980s house-price fall","E1981_FX":"Early-1980s dollar surge","E1989_RATE":"Late-1980s monetary tightening","E1991_HOUSING":"Early-1990s housing bust","E1991_BANK":"Early-1990s banking crises (Nordics, UK, Switzerland, Italy)","E1992_OUTPUT":"Early-1990s recession (1992-93)","E2002_EQUITY":"Dot-com bust","E2007_BANK":"Global financial crisis","E2008_EQUITY":"GFC equity crash","E2008_FX":"Dollar rally during the GFC","E2009_HOUSING":"GFC-era housing bust","E2009_OUTPUT":"Great Recession","E2020_OUTPUT":"COVID-19 recession"}
CONTEXT={"R2005_FX":"Euro-area members are counted as separate countries, so the euro's 2005 fall against the dollar flags many at once. The links to 2007-08 events are probably spurious.","E1873_BANK":"Vienna and New York crashes that opened the Long Depression.","E1890_BANK":"Barings' near-failure after its Argentine exposure.","E1907_BANK":"New York trust panic; a spur to creating the Federal Reserve.","E1929_OUTPUT":"Wall Street crash, US bank failures and gold-standard transmission.","E1930_FX":"Sterling left gold in September 1931; others followed in 1931-36.","E1973_INFL":"Followed the end of Bretton Woods and the 1973 oil price shock.","E1973_RATE":"Includes the US Volcker tightening of 1979-81.","E2007_BANK":"US subprime losses spread through interbank and cross-border funding.","E2020_OUTPUT":"Pandemic lockdowns; JST data end in 2020, so the tail is not observable there (see the US row).","E2022_RATE_US":"Fastest US tightening since the early 1980s."}
TPH={'BANK':'banking crises','OUTPUT':'contractions in real GDP per head','INFL':'inflation of 10% or more','DEFL':'deflation of 5% or more','EQUITY':'real equity falls of 35% or more over two years','HOUSING':'real house-price falls of 15% or more over two years','RATE':'short-term rate rises of 3 points or more in a year','FX':'depreciations of 20% or more against the dollar'}
RULE_RR={'DEFAULT_EXT':'RR external default or rescheduling: >=4 countries with a new episode within a window (gaps up to 3 years merged)','DEFAULT_DOM':'RR domestic default (incl. deposit freezes): >=3 countries with a new episode','BANK':'RR event-dated banking crisis: >=6 countries with a new crisis (gaps up to 2 years merged)','INFL':'RR inflation crisis (annual inflation above 20%): >=7 countries with a new episode','FX':'RR currency crash (annual depreciation of 15% or more, debasement or conversion): >=8 countries with a new episode','EQUITY':'RR stock market crash (real prices down more than 25%): >=8 countries in a year (gaps up to 1 year merged)'}
TPH_RR={'DEFAULT_EXT':'new external sovereign defaults or reschedulings','DEFAULT_DOM':'new domestic sovereign defaults','BANK':'new banking crises','INFL':'new inflation crises (over 20% a year)','FX':'new currency crashes (15% or more depreciation, debasement or conversion)','EQUITY':'real stock price crashes (over 25%)'}
TM_RR={'DEFAULT_EXT':'years after the default wave ends until each country\'s default episode ends (as dated by Reinhart and Rogoff)','DEFAULT_DOM':'years after the default wave ends until each country\'s domestic default episode ends','BANK':'years after the crisis window until real GDP per head (Maddison) regains its pre-crisis peak','INFL':'years after the inflation window until annual inflation is below 10%','FX':'years after the crash window until annual depreciation is below 5%','EQUITY':'years after the crash window until real GDP per head (Maddison) regains its pre-crash peak'}
TYPEPH={'BANK':'Banking crises','INFL':'Inflation crises','FX':'Currency crashes','EQUITY':'Stock market crashes','DEFAULT_EXT':'External defaults','DEFAULT_DOM':'Domestic defaults'}
RRNAMES={'R1826_DEFAULT_EXT':'Defaults of the 1820s (Latin America, Greece)','R1876_DEFAULT_EXT':'Defaults of the mid-1870s','R1892_DEFAULT_EXT':'Defaults of the early 1890s','R1889_BANK':'Banking crises around the Baring crisis, 1889-90','R1893_BANK':'Panic of 1893 banking crises','R1907_BANK':'Panic of 1907','R1914_BANK':'Banking crises at the outbreak of World War I','R1914_DEFAULT_EXT':'World War I-era defaults','R1916_INFL':'World War I inflation','R1918_FX':'Post-WWI currency crashes','R1919_EQUITY':'Post-WWI stock market crashes','R1920_BANK':'Post-WWI banking crises','R1929_BANK':'Great Depression banking crises','R1930_EQUITY':'Great Depression stock market crashes','R1930_FX':'Currency crashes and gold-standard exits, 1930-33','R1931_DEFAULT_EXT':'Great Depression sovereign defaults','R1932_DEFAULT_DOM':'Great Depression domestic defaults','R1939_INFL':'World War II inflation','R1940_DEFAULT_EXT':'World War II-era defaults','R1945_FX':'Post-WWII devaluations, 1945-50','R1945_INFL':'Post-WWII inflation','R1966_FX':'Late-1960s devaluations','R1972_EQUITY':'1973-74 stock market crashes','R1973_INFL':'1973-74 inflation surge','R1979_INFL':'Second oil-shock inflation, 1979-80','R1980_DEFAULT_EXT':'1980s debt crisis: external defaults','R1980_FX':'Early-1980s currency crashes','R1981_BANK':'Early-1980s banking crises','R1981_DEFAULT_DOM':'1980s debt crisis: domestic defaults','R1993_BANK':'1990s emerging-market banking crises','R2007_BANK':'Global financial crisis banking crises','R2007_EQUITY':'Global financial crisis stock market crashes','R2008_FX':'Global financial crisis currency crashes'}
RULE={'BANK':'JST systemic banking crisis dummy in >=3 economies','OUTPUT':'real GDP per head falls >=2% in >=6 economies (post-1946 also any fall in >=10)','INFL':'CPI inflation >=10% in >=5 economies','DEFL':'CPI inflation <=-5% in >=4 economies','EQUITY':'two-year real equity total return <=-35% in >=4 economies','HOUSING':'two-year real house-price change <=-15% in >=3 economies','RATE':'short-term rate up >=3 points in a year in >=4 economies','FX':'USD exchange rate up >=20% in a year in >=5 economies','CURVE':'US 10y-2y Treasury spread below zero for >=20 trading days (gaps under 120 days merged)'}
TM={'BANK':'years after the crisis window until real bank loans regain their peak (0 if credit never fell below it within 8 years)','OUTPUT':'years after the contraction until real GDP per head regains its pre-contraction peak','INFL':'years after the inflation window until annual inflation is below 5%','DEFL':'years after the deflation window until annual inflation is non-negative','EQUITY':'years after the crash window until the real equity total-return index regains its pre-crash level','HOUSING':'years after the bust window until real house prices regain their pre-bust level','RATE':'years after the shock window until the short-term rate is within 1 point of its pre-shock level','FX':'years after the depreciation window until depreciation is below 5% a year'}
NM={'Belgium':'Belgium'}
import csv
def cl(cs): return ', '.join(cs) if len(cs)<=6 else ', '.join(cs[:5])+f' and {len(cs)-5} others'
def isus(x): return x['scope'].startswith('US')
for e in ev:
    e['overlaps']=[o['id'] for o in ev if o is not e and o['scope']!=e['scope'] and not isus(o) and not isus(e) and o['type']==e['type'] and o['type'] in ('BANK','INFL','FX','EQUITY') and o['start']<=e['end']+1 and e['start']<=o['end']+1]
rows=[]
for e in ev:
    us_=e['scope'].startswith('US'); t=e['type']
    if us_:
        if t=='OUTPUT': name=f"US recession {e['start_date']} to {e['end_date']}"; desc=f"NBER-dated US recession lasting {e['acute_months']} months."
        elif t=='CURVE': name=f"US yield-curve inversion {e['start_date']} to {e['end_date']}"; desc=f"The 10-year minus 2-year Treasury spread stayed below zero for about {e['acute_months']} months."
        elif t=='INFL': name="US inflation surge 2021-23"; desc=f"CPI inflation at or above 5% from {e['start_date']} to {e['end_date']}."
        else: name="US tightening cycle 2022-23"; desc=f"Fed funds rate raised from near zero to its peak between {e['start_date']} and {e['end_date']}."
        acute=round(e['acute_months']/12,2); tm=e['tail_metric']
    else:
        rr=e['id'].startswith('R')
        if rr:
            name=RRNAMES.get(e['id'],f"{TYPEPH[t]} {e['start']}" if e['start']==e['end'] else f"{TYPEPH[t]} {e['start']}-{e['end']}"); acute=e['end']-e['start']+1; tm=TM_RR[t]
            desc=f"{e['n']} of 69 countries had {TPH_RR[t]} between {e['start']} and {e['end']}: {cl(e['countries'])}."
        else:
            name=NAMES.get(e['id'],e['id']); acute=e['end']-e['start']+1; tm=TM[t]
            desc=f"{e['n']} of 18 economies had {TPH[t]} between {e['start']} and {e['end']}: {cl(e['countries'])}."
    nd=len(e['down']); cls='cascade' if nd>=2 else 'single_link' if nd==1 else 'none'
    lb=bool(e['tail_n'] and (e['tail_cens']>=e['tail_n']/2 or (not us_ and e['tail_med'] is not None and e['tail_med']>=e['last']-e['end'])))
    rows.append(dict(event_id=e['id'],name=name,scope=e['scope'],type=t,start=e['start_date'],end=e['end_date'],acute_years=acute,countries_n=e['n'],countries='; '.join(e['countries']),
      description=desc,tail_metric=tm,tail_years_median=e['tail_med'],tail_years_p75=e['tail_p75'],tail_years_max=e['tail_max'],
      tail_is_lower_bound=lb if e['tail_med'] is not None else '',tail_countries_measured=e['tail_n'],
      gdp_recovery_years_median=e['gdp_rec'],gdp_loss_pct_median=None if e['gdp_loss'] is None else round(e['gdp_loss'],1),
      us_unemployment_tail_years=e.get('us_unemp_tail'),cascade_class=cls,is_cascade=(cls=='cascade'),triggers_n=nd,triggers=' '.join(e['down']),triggered_by=' '.join(e['up']),
      context=CONTEXT.get(e['id'],''),detection_rule=(RULE_RR if e['id'].startswith('R') else RULE)[t],overlaps_with=' '.join(e['overlaps']),source=e['source']))
cols=list(rows[0])
with open(OUT+'events.csv','w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=cols); w.writeheader(); w.writerows(rows)
print(len(rows),'events written')
