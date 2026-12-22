import pandas as pd, numpy as np
import os
R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..'))+'/'
def load():
    d=pd.read_excel(R+'jorda-schularick-taylor-macrohistory-r6/JSTdatasetR6.xlsx').sort_values(['country','year']).reset_index(drop=True)
    g=d.groupby('country')
    d['gdppc']=d.rgdpmad
    d['gr']=g.gdppc.pct_change()*100
    d['infl']=g.cpi.pct_change()*100
    d['rhp']=d.hpnom/d.cpi
    d['hp_chg']=d.groupby('country').rhp.pct_change()*100
    d['eq_real']=((1+d.eq_tr)/(1+d.infl/100)-1)*100
    d['stir_chg']=g.stir.diff()
    d['fx_chg']=g.xrusd.pct_change()*100
    d['rloans']=d.tloans/d.cpi
    return d
