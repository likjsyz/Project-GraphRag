from model import *
from decimal import Decimal
from datetime import datetime
data=graph()
def link(s,k,o):
 assert properties[k][-1],k
 data.add((I[s],Q[k],I[o]))
def node(s,typ,**kw):
 assert typ in classes,typ
 data.add((I[s],RDF.type,Q[typ]))
 for k,v in kw.items():
  if v is None or v=='':continue
  dom,cn,rng,card,src,note,obj=properties[k]
  if obj: link(s,k,v)
  else:
   if rng=='boolean':assert v in ('是','否',True,False);v=v in ('是',True)
   if rng=='dateTime': v=datetime.fromisoformat(v)
   if rng=='decimal':
    v=Decimal(str(v))
    if v.as_tuple().exponent==0: v=v.quantize(Decimal('0.0'))
   data.add((I[s],Q[k],Literal(v,datatype=XSD[rng])))
 return s
def proof(k,key,where,excerpt=''):
 s='file'+k
 node(s,'Source',path=files[k].relative_to(ROOT).as_posix(),digest=hashes[k],version={'08':'2022年度','32':'宁政办发〔2023〕20号','05':'2010年3月','41':'2019-04-28','40':'2019-02-19'}.get(k),validity={'08':'2022年度超标洪水防御语境','32':'按§5.3自发布起施行，后续替代关系待核'}.get(k))
 for a,c in duplicates.items():
  if k==c: node(s,'Source',path=files[a].relative_to(ROOT).as_posix())
 return node('src'+k+'_'+key,'Evidence',locator=where,excerpt=excerpt,source=s)
wd=node('WD','Gate',name='武定门闸',alias='武定门节制闸',function='防洪排涝',onRiver='qhRiver',referenceStation='ds',evidence=proof('40','intro','工程简介首段及图注'))
xh=node('XH','Gate',name='秦淮新河闸',function='排洪、引潮',partOf='hub',onRiver='newRiver',referenceStation='ds',evidence=proof('41','intro','工程简介首段'))
node('hub','Hub',name='秦淮新河水利枢纽',onRiver='newRiver',evidence='src41_intro')
for k,n in [('newRiver','秦淮新河'),('qhRiver','秦淮河'),('yangtze','长江')]:node(k,'River',name=n)
for g,k,f in [(wd,'14','KFAC000NA00000013'),(xh,'16','KFA0300NA00000443')]:
 node(g,'Gate',deviceCode=f,evidence=proof(k,'B2','同名工作表 B2，设备侧编号'))
for sid,code,riv,g in [('ds','62702350','qhRiver',None),('ws','62702451','qhRiver',wd),('xs','62702400','newRiver',xh),('ws2','62702450','qhRiver',None)]:
 x,=[x for x in get('23') if x['STCD']==code]
 node(sid,'Station',name=x['STNM'].strip(),stcd=code,sttp=x['STTP'].strip(),longitude=x['LGTD'],latitude=x['LTTD'],datum=x['DTMNM'].strip(),onRiver=riv,monitors=g,evidence=proof('23',code,'STCD='+code))
 if g:link(sid,'evidence',proof('15' if g==wd else '17',code,'历史水情 STCD='+code))
for i,(g,name,v,u) in enumerate([(wd,'总孔数',6,'孔'),(wd,'单孔净宽',8,'m'),(xh,'总孔数',12,'孔'),(xh,'设计排洪流量',800,'m³/s')]):
 link(g,'hasParameter',node('param'+str(i),'Parameter',quantity=name,magnitude=v,paramUnit=u,evidence=proof('05','p59','刊59页引言，按印刷图像核对') if g==wd else 'src41_intro'))
# 5~16 列与指标对齐，变化事件由全量工况定义。
metrics=[('dsZ','ds','水位','东山','m','实况'),('dsRise','ds','水位涨幅','东山','m','过去3小时差')]
for g in [wd,xh]:
 for suffix,kind,pos,unit in [('Up','水位','闸上','m'),('Down','水位','闸下','m'),('Head','水位差','闸上减闸下','m'),('Count','开孔数','全闸','孔'),('Q','总过闸流量','全闸','m³/s')]:
  metrics.append((g+suffix,g,kind,pos,unit,'实况'))
for k,obj,kind,pos,u,b in metrics+[('tide','yangtze','潮位','具体点位待核','m','实况'),('inner','qhRiver','内河水位','具体点位待核','m','实况'),('demand','qhRiver','引水要求','','类别','当前业务状态'),('rain','qhRiver','降雨等级','流域','类别','天气预报')]:
 node(k,'Metric',kind=kind,position=pos,unit=u,basis=b,about=obj)
def threshold(k,role,v,src):
 return node(k,'Limit',purpose=role,amount=v,limitUnit='m',datumRef='吴淞',evidence=src)
node('dept','Agency',name='江苏省水利厅');node('office','Agency',name='江苏省秦淮河水利工程管理处')
node('plum','Period',name='汛期内梅雨期',definition='须有当年入出梅依据，不能只按月份决定')
node('other','Period',name='汛期其他时段',definition='5月1日至9月30日且能确认不属当年梅雨期')
node('flood','Period',name='洪水期',definition='按原预案洪水期场景核定，不自行换算日期')
def rule(k,f,loc,scope,expr,goal,verb,modal,period=None,prior=False,context=None):
 src=proof(f,k,loc)
 r=node(k,'Rule',scope=scope,status='原文已定位，未作现行适用认定',ruleType='市级方案' if f=='32' else '年度预案',evidence=src,period=period,when=expr,yields=k+'Plan',context=context)
 plan=node(k+'Plan','Plan',planType=scope,goal=goal)
 for g in [wd,xh]:
  link(plan,'action',node(k+g,'Action',verb=verb,modal=modal,target=g))
  link(g,'evidence',src)
 if prior:link(k+wd,'priorityOver',k+xh)
 if f=='08':
  node(plan,'Plan',decidedBy='dept',organizedBy='office',evidence=proof(f,'agency','第17页 九（二）3，仅排水调度事项'))
sec='《南京市防御洪水方案》§3.3（6）'
for k,f,period,v,role,locator in [('R1','32','plum','7.0','防洪控制',sec+'②第一分句，梅雨期'),('R2','32','other','7.5','防洪控制',sec+'②第一分句，汛期其他时段'),('R3','08','flood','8.8','警戒','第6页 五（一）1（2）第一分句')]:
 src=proof(f,k,locator)
 lim=threshold(k+'Limit',role,v,src)
 expr=node(k+'Atom','Atom',lhs='dsZ',comparator='GT',limit=lim)
 aim=node(k+'Goal','Goal',objective='东山水位不超过相应'+role+'水位',goalMetric='dsZ',targetOp='LE',bound=lim)
 rule(k,f,locator,'洪水期排洪',expr,aim,'开闸排水','视情',period,True)
node('both','Group',logic='AND',term=node('higher','Atom',lhs='tide',rhsMetric='inner',comparator='GT'))
link('both','term',node('none','Atom',lhs='demand',comparator='EQ',literal='无'))
rule('R4','32',sec+'③','防倒灌','both',node('avoid','Goal',objective='防止江水倒灌'),'关闸','应及时',context='内河、长江具体测点待核。引水需求须有明确记录。')
rule('R5','32',sec+'①第一分句','水位预降',node('rainAtom','Atom',lhs='rain',comparator='EQ',literal='有较大降雨'),node('lower','Goal',objective='预降东山水位',goalMetric='dsZ',low='6.5',high='6.8',targetOp='区间',approximate=True),'开闸抢排','应适时，利用长江潮位涨落规律',context='较大降雨未数值化。自排受阻时涉及新河站抽排的分句留在原文。')
for key,stamp,msg in [('1046','17:10','3孔0.5米'),('1074','20:30','3孔1.0米')]:
 node('log'+key,'Log',stamp='2023-06-17 '+stamp,logType='图示过程记载',message='武定门节制闸调整为'+msg,mentions=wd,evidence=proof('09',key,'#SvgjsText'+key))
selected={'CASE_'+s for s in ['202306171300','202404031100','202404102000','202405071200','202406261300','202408190700','202408190800']}
def history():
 ids=set()
 for i,c in enumerate(C,2):
  k=c['case_id']
  if k not in selected:continue
  node(k,'Case',caseClass=c['案例类别'],mode=c['调度类型'],direction=c['调度方向'],reference=c['参考工况ID'],baseline=c['观察基准工况ID'],evidence=proof('03',k,f'行{i} · '+k),reason=c['补充入选原因'],warningFlow=c['主窗口流量待核'],reversal=c['调整期间反转指标'],mixed=c['维持期复合水情'],preOther=c['调度前3h有其他调整'],postOther=c['调度后3h有其他调整'])
  for ix,hr in enumerate([1,3,6]):
   v=list(c.values())[34+ix*7:41+ix*7]
   if v[1]:ids.add(v[1])
   link(k,'follow',node(k+'H'+str(hr),'FollowUp',horizon=hr,availability=v[0],end=v[1],dz=v[2],wdHead=v[3],xhHead=v[4],wdFlow=v[5],xhFlow=v[6]))
 for i,j in enumerate(J,2):
  k,t=list(j.values())[:2]
  if k not in selected:continue
  ids.add(t)
  link(k,'step',node(k+'_'+t,'Step',at=t,ordinal=j['时序编号'],role=j['关系类型'],dr=j['相对参考时刻_h'],db=j['相对观察基准_h'],membership=j['事件归属'],rank=j['本次调整序号'],involves=j['event_id'],evidence=proof('04',str(i),f'行{i} · {k} / {t}')))
 for i,h in enumerate(H,2):
  t=h['condition_id']
  if t not in ids:continue
  e=h['event_id'];n=h['下一工况ID']
  node(t,'Snapshot',time=h['工况时间'],row=h['原表行号'],segment=h['segment_id'],recomputable=h['3小时涨幅可连续复算'],evidence=proof('02',t,f'行{i} · '+t),event=e,next=n if n in ids else None)
  for ix,(mk,g,kind,pos,u,b) in enumerate(metrics):
   meta={}
   if ix in [6,11]:
    off=16 if ix==6 else 20
    tag,raw,rev,warn=list(h.values())[off:off+4]
    meta=dict(rawTag=raw,revised=rev,warning=warn)
   else:tag='派生' if ix in [4,9] or (ix==1 and h['3小时涨幅可连续复算']=='是') else '表载'
   link(t,'reading',node(t+'_'+mk,'Reading',metric=mk,value=list(h.values())[4+ix],method=tag,**meta))
  if e:
   node(e,'Event')
   for g,v in zip([wd,xh],list(h.values())[26:28]):
    if int(v):link(e,'change',node(e+g,'Change',delta=v,gate=g))
history()
if __name__=='__main__':
 data.serialize(OUT/'05_实例.ttl',format='turtle')
 print(len(data))
