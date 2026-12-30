def variants(p):
 defaults=dict(stage='E',arm='M',bp=p['friction_bps_each'],cap=p['bar_participation_cap'],risk=p['risk_fraction'],cash=p['cash_cny'],model='res')
 vs={}
 def add(name,**kw):vs[name]=dict(defaults,**kw)
 add('DAILY_ONLY',stage='daily')
 add('DAILY_SIMPLE',stage='daily',model='line',ratio=None)
 add('DAILY_H',stage='daily',arm='H')
 add('M_E');add('M_SIMPLE',model='line',ratio=None);add('H_E',arm='H')
 for arm in ['M','H']:
  add(arm+'_D',arm=arm,stage='D')
  add(arm+'_D_price',arm=arm,stage='D',model='double')
  add(arm+'_E_price',arm=arm,model='double')
 add('M_first',arm='first')
 for k in ['line','highflat','lag','dynamic']:add('M_'+k,model=k)
 add('M_prev',prev=True);add('M_free',ratio=None);add('M_positive',ratio=0);add('M_15',ratio=1.5)
 add('H_free',arm='H',ratio=None)
 add('M_local',local=True);add('M_stress',stress=2)
 add('M_flow',flow_filter=1.3)
 controls=dict(delay=dict(delay=1),equal=dict(scenario='equal'),touch=dict(scenario='touch'),partial=dict(scenario='partial'),
  thin=dict(cap=.005),bp10=dict(bp=10),half=dict(risk=p['risk_control_fraction']),cash20=dict(cash=p['cash_control_cny']),
  fast=dict(alarm='fast'),wait=dict(alarm='wait'),lineonly=dict(line_only=True),t940=dict(recheck=1),t950=dict(recheck=3),warn=dict(warning=True),
  money=dict(hard='money'),L=dict(hard='L'),close=dict(hard='close'),low=dict(use_low=True),
  fixedF=dict(protect='fixed'),trail=dict(protect='trail'),target=dict(protect='target'),open1=dict(fixed=1),
  stale1=dict(stale=1),stale2=dict(stale=2),stale3=dict(stale=3),max8=dict(maxdays=8),max12=dict(maxdays=12))
 for base in ['M_E','H_E','M_SIMPLE','M_D_price','H_D_price']:
  for name,mods in controls.items():
   if base.endswith('price') and name not in list(controls)[:8]:continue
   vs[base+'_'+name]=dict(vs[base],**mods)
 for base in list(vs):
  if base in ['M_E','H_E','M_SIMPLE','M_D','H_D','M_D_price','H_D_price','M_E_price','H_E_price','M_first','M_line','M_highflat','M_lag','M_dynamic','M_free','M_positive','M_15','M_local','M_stress','M_flow','H_free']:
   vs[base+'_T3']=dict(vs[base],fixed=3)
 return vs
