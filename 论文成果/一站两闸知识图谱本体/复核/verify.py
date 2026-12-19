from examples import *
import mapping, subprocess,sys
from datetime import timedelta
from pyshacl import validate
from rdflib.compare import isomorphic
from decimal import Decimal as D
def run():
 assert __debug__
 export()
 subprocess.run([sys.executable,str(Path(__file__).with_name('sources.py'))],check=True)
 data.serialize(OUT/'05_实例.ttl',format='turtle')
 g=Graph().parse(OUT/'05_实例.ttl')
 assert isomorphic(data,g)
 o=Graph().parse(OUT/'03_本体.ttl');s=Graph().parse(OUT/'04_约束.ttl')
 def conforms(d):
  ok,report,txt=validate(d,shacl_graph=s,ont_graph=o)
  if not ok:print(txt[:700])
  return ok
 assert conforms(g)
 # Verify asserted type hierarchy and predicate domains even without OWL inference.
 for a,p,b in g:
  if p==RDF.type:continue
  key=str(p)[len(str(Q)):]
  d,_,r,_,_,_,obj=properties[key]
  def matches(x,target):
   typ,=g.objects(x,RDF.type)
   cls=str(typ)[len(str(Q)):]
   while cls!='-':
    if cls==target:return True
    cls=classes[cls][2]
   return False
  assert matches(a,d) and (matches(b,r) if obj else b.datatype==XSD[r]),(a,p,b)
 broken=graph()
 for triple in data:broken.add(triple)
 def err(s,k,val):
  broken.add((I[s],Q[k],val))
 err('higher','literal',Literal('无',datatype=XSD.string))
 err('both','term',I.both)
 err('CASE_202405071200H6','end',I.C202405071800)
 err('R4WD','priorityOver',I.R4WD)
 z=next(g.subjects(RDF.type,Q.Change))
 broken.set((z,Q.delta,Literal(0)))
 err('R1WD','target',I.hub)
 broken.set((I.E202408190800WD,Q.gate,I.XH))
 broken.set((I.C202408190800_WDUp,Q.metric,I.WDDown))
 broken.set((I.CASE_202408190700_C202408190800,Q.involves,I.E202406261700))
 ok,rep,txt=validate(broken,shacl_graph=s,ont_graph=o)
 assert not ok,txt
 bad={str(x).split('/')[-1] for x in rep.objects(None,SH.focusNode)}
 assert {'E202408190800','C202408190800','CASE_202408190700_C202408190800'}<=bad
 assert {'higher','both','CASE_202405071200H6','R4Plan','R1WD',str(z).split('/')[-1]}<=bad,(bad,txt)
 assert any(rep.objects(None,SH.sourceConstraintComponent)) and len(set(rep.subjects(SH.sourceConstraintComponent,SH.ClassConstraintComponent)))>=1
 print('SHACL passed',len(g))
 by={x['condition_id']:x for x in H}; cases={x['case_id']:x for x in C}
 assert len(H)==len(by)==5342 and len(C)==len(cases)==269
 assert len(J)==len({(j['case_id'],j['condition_id']) for j in J})==4243
 tr=lambda x:datetime.fromisoformat(x['工况时间'])
 hour=timedelta(hours=1)
 members=defaultdict(list);inc=defaultdict(set)
 for j in J:
  c,t=j['case_id'],j['condition_id'];assert c in cases and t in by
  members[c].append(j);inc[t].add(c)
 count=Counter()
 for i,h in enumerate(H):
  v=list(h.values());n=H[i+1] if i+1<len(H) else None
  assert v[28]==(n['condition_id'] if n and tr(n)-tr(h)==hour else '')
  assert int(v[29])==len(inc[v[0]])
  assert 0<=int(v[9])<=6 and 0<=int(v[14])<=12
  assert all(D(v[j])-D(v[j+1])==D(v[j+2]) for j in [6,11])
  if i and tr(h)-tr(H[i-1])==hour:
   u=list(H[i-1].values())
   assert v[1]==u[1]
   delta=[int(v[j])-int(u[j]) for j in [9,14]]
   assert delta==list(map(int,v[26:28])) and bool(v[25])==any(delta)
   count['changes']+=sum(bool(d) for d in delta)
  else:assert not any(v[25:28])
  if v[24]=='是':assert D(v[4])-D(H[i-3]['东山水位 (m)'])==D(v[5]) and tr(h)-tr(H[i-3])==3*hour
 assert count['changes']==398
 for key,c in cases.items():
  v=list(c.values());js=members[key];window=[by[j['condition_id']] for j in js]
  ref,base=by[v[9]],by[v[33]]
  assert window[3]==ref and base in window and len(window)==int(v[7])==int(v[6])+1
  assert (v[4],v[5])==(window[0]['工况时间'],window[-1]['工况时间'])
  assert (v[8],v[32])==(ref['工况时间'],base['工况时间'])
  assert all(a['下一工况ID']==b['condition_id'] for a,b in zip(window,window[1:]))
  assert sum(j['关系类型']=='决策参考工况' for j in js)==1 and js[3]['关系类型']=='决策参考工况'
  for i,(j,h) in enumerate(zip(js,window),1):
   assert int(j['时序编号'])==i and j['event_id']==h['event_id'] and j['工况时间']==h['工况时间']
   assert tr(h)-tr(ref)==hour*int(j['相对参考时刻_h']) and tr(h)-tr(base)==hour*int(j['相对观察基准_h'])
   assert (j['事件归属']=='本次调整')==(j['关系类型']=='调度执行工况')==bool(j['本次调整序号'])
   if j['事件归属']=='本次调整':assert list(j.values())[-2:]==list(h.values())[26:28]
  acts=[j for j in js if j['事件归属']=='本次调整']
  assert len(acts)==int(v[26]) and bool(acts)==(v[2]=='主动调整')
  assert [int(j['本次调整序号']) for j in acts]==list(range(1,len(acts)+1))
  assert tr(base)==(tr(acts[-1]) if acts else tr(ref)+hour)
  rv,bv=list(ref.values()),list(base.values())
  assert [D(x) for x in v[10:20]]==[D(rv[i]) for i in [4,5,6,7,8,11,12,13,9,14]]
  assert list(map(int,v[22:24]))==[int(bv[i])-int(rv[i]) for i in [9,14]]
  for i,z in [(64,16),(68,20)]:
   assert v[i]==rv[z]
   assert [int(n) for n in v[i+1:i+4]]==[sum(list(h.values())[z]==tag for h in window) for tag in ['原值','估算','规则补零']]
  overlap=set().union(*(inc[x['condition_id']] for x in window))-{key}
  assert (set(v[62].split('|')) if v[62] else set())==overlap
  for hr,idx in [(1,34),(3,41),(6,48)]:
   status,t,*vals=v[idx:idx+7]; x=base; other=False
   for _ in range(hr):
    x=by.get(x['下一工况ID'])
    if not x:break
    if x['event_id']:other=True
   assert status==('观测不足' if not x else '另有调整' if other else '无其他调整')
   if not x or (hr==6 and other):assert not t and not any(vals)
   else:
    assert t==x['condition_id']
    assert list(map(D,vals))==[D(list(x.values())[j])-D(bv[j]) for j in [4,8,13,10,15]]
    count['end']+=1
    if hr==6 and x not in window:count['external']+=1
 assert (count['end'],count['external'])==(720,92)
 queries=[
 ('已编码条款对应哪些规则、措施及出处','SELECT ?r ?verb ?g ?where WHERE { ?r a qh:Rule ; qh:yields/qh:action ?a ; qh:evidence/qh:locator ?where . ?a qh:target ?g ; qh:verb ?verb } ORDER BY ?r ?g',10),
 ('防倒灌条件的右项分别是什么','SELECT ?left ?op ?right WHERE { ex:R4 qh:when/qh:term ?a . ?a qh:lhs ?left ; qh:comparator ?op ; (qh:rhsMetric|qh:literal) ?right }',2),
 ('同一工况在两案中各承担什么角色','SELECT ?case ?role ?use WHERE { ?case qh:step ?s . ?s qh:at ex:C202408190800 ; qh:role ?role ; qh:membership ?use }',2),
 ('同一小时两闸各变几孔','SELECT ?g ?n WHERE { ex:C202408190800 qh:event/qh:change ?a . ?a qh:gate ?g ; qh:delta ?n }',2),
 ('同一案例两闸先后如何变化','SELECT ?rank ?time ?g ?n WHERE { ex:CASE_202406261300 qh:step ?s . ?s qh:rank ?rank ; qh:at/qh:time ?time ; qh:involves/qh:change ?a . ?a qh:gate ?g ; qh:delta ?n } ORDER BY ?rank',2),
 ('主窗口外的6小时读数能否查询','SELECT ?t ?dz WHERE { ex:CASE_202406261300 qh:follow ?f . ?f qh:horizon 6 ; qh:end ?t ; qh:dz ?dz . FILTER NOT EXISTS { ex:CASE_202406261300 qh:step/qh:at ?t } }',1),
 ('另有调整时后6小时是否留空','SELECT ?state ?dz WHERE { ex:CASE_202405071200 qh:follow ?f . ?f qh:horizon 6 ; qh:availability ?state . OPTIONAL { ?f qh:dz ?dz } }',1),
 ('同名闸测站是否全部映射','SELECT ?code ?g WHERE { ?s a qh:Station ; qh:name ?n ; qh:stcd ?code . FILTER (STR(?n)="武定门闸") OPTIONAL { ?s qh:monitors ?g } }',2)]
 queries.append(('东山水位7.46 m、3小时涨幅0.02 m时，两闸历史动作是否相同','''SELECT ?case ?wd0 ?wd1 ?xh0 ?xh1 WHERE {
 ?case qh:reference ?r ; qh:baseline ?b .
 FILTER EXISTS { ?r qh:reading [ qh:metric ex:dsZ ; qh:value 7.46 ] }
 FILTER EXISTS { ?r qh:reading [ qh:metric ex:dsRise ; qh:value 0.02 ] }
 OPTIONAL { ?r qh:reading [ qh:metric ex:WDCount ; qh:value ?wd0 ] }
 OPTIONAL { ?r qh:reading [ qh:metric ex:XHCount ; qh:value ?xh0 ] }
 OPTIONAL { ?b qh:reading [ qh:metric ex:WDCount ; qh:value ?wd1 ] }
 OPTIONAL { ?b qh:reading [ qh:metric ex:XHCount ; qh:value ?xh1 ] }
} ORDER BY ?case''',2))
 text=['# 实例查询与复核记录','以 05_实例.ttl 为数据集。每个代码块单独运行。下列结果来自本次实际执行，行数仅针对样例。第9条以东山水位与涨幅为输入，wd0、wd1 分别为武定门参考和基准时的孔数，xh0、xh1 为新河对应孔数。']
 for i,(title,q,expected) in enumerate(queries,1):
  code=f'PREFIX qh: <{Q}>\nPREFIX ex: <{I}>\n'+q.replace(' WHERE { ',' WHERE {\n  ').replace(' . ',' .\n  ').replace(' } ORDER','\n} ORDER')
  r=g.query(code);res=list(r);assert len(res)==expected
  if i==6:assert res[0][1].toPython()==D('-0.17')
  if i==7:assert res[0][1] is None
  if i==4:assert {int(x[1]) for x in res}=={6,-6}
  if i==9:assert [tuple(v.toPython() for v in x[1:]) for x in res]==[(1,2,0,0),(6,4,0,0)]
  text+=['## '+str(i)+'　'+title,'```sparql\n'+code+'\n```','| '+' | '.join(map(str,r.vars))+' |\n|'+'---|'*len(r.vars)+'\n'+'\n'.join('| '+' | '.join('未绑定' if val is None else str(val).replace(str(I),'') for val in row)+' |' for row in res)]
 save('附表/实例查询.md','\n\n'.join(text))
 print('All checks passed',len(g),len(o),len(s),count)
if __name__=='__main__':run()
