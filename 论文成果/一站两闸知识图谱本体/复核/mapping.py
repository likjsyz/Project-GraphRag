from model import *
rows=[['文件编号','列次','原字段','处理','本体路径或计算口径','说明']]
def block(f,a,b,handling,target,note):
 names=list({'02':H,'03':C,'04':J}[f][0])
 for i in range(a,b+1):rows.append([f,i,names[i-1],handling,target,note])
def one(f,i,target,note,tag='直接'):block(f,i,i,tag,target,note)
one('02',1,'Snapshot IRI','保留 C 前缀，同批唯一。','主键')
for i,k in enumerate(['segment','row','time'],2):one('02',i,'Snapshot.'+k,properties[k][5])
for i,k in enumerate(['dsZ','dsRise','WDUp','WDDown','WDHead','WDCount','WDQ','XHUp','XHDown','XHHead','XHCount','XHQ'],5):
 one('02',i,'Snapshot.reading → Reading.value / metric → '+k,'指标见实例。开孔为整数孔数，水位差为闸上减闸下，单位见原列。')
for i,code in [(17,'WDQ'),(21,'XHQ')]:
 for n,k in enumerate(['method','rawTag','revised','warning']):
  one('02',i+n,code+' 对应 Reading.'+k,properties[k][5])
one('02',25,'Snapshot.recomputable','否时不把原涨幅当连续序列复算值。')
one('02',26,'Snapshot.event → Event IRI','无变化或无前值留空。','外键')
for i,g in [(27,'WD'),(28,'XH')]:
 one('02',i,'Event.change → Change.delta / gate → '+g,'非零才建变化，零表示孔数未变，段首空表示无可比前值。','条件')
one('02',29,'Snapshot.next','只连接段内相邻整点。','外键')
one('02',30,'入向 Step.at 数','全库计数，子图可能较小。','派生核验')
one('03',1,'Case IRI','保留 CASE_ 前缀。','主键')
for i,k in {2:'caseClass',3:'mode',22:'direction',56:'reason',58:'reversal',59:'mixed',60:'preOther',61:'postOther',64:'warningFlow'}.items():
 one('03',i,'Case.'+k,properties[k][5])
for i,txt in {4:'reference.segment',5:'首 Step.at.time',6:'末 Step.at.time',7:'末时刻 − 首时刻（小时）',8:'Step 数',9:'reference.time',21:'两闸净变化的非零对象，双零为无',23:'baseline.WDCount − reference.WDCount',24:'baseline.XHCount − reference.XHCount',25:'baseline.WDCount',26:'baseline.XHCount',27:'归属本次的 Step 数',28:'首个本次 Step.at.time',29:'末个本次 Step.at.time',30:'末次 − 首次（小时）',31:'按 rank 排列各次对象与方向',32:'参考和各次本次调整后的 WDCount、XHCount',33:'baseline.time',57:'主窗口全部相邻工况由 next 连接',62:'是否共享 Step.at',63:'按共享 Step.at 收集其他案ID，去重，分隔符 |'}.items():
 one('03',i,'Case → '+txt,'全量图中由引用关系还原，维持案例无首次或末次调整。','派生核验')
for i,k in [(10,'reference'),(34,'baseline')]:one('03',i,'Case.'+k,'两种时间锚点分开。','外键')
for i,k in enumerate(['dsZ','dsRise','WDUp','WDDown','WDHead','XHUp','XHDown','XHHead','WDCount','XHCount'],11):
 one('03',i,'Case.reference → Snapshot.reading → '+k,'参考时刻特征副本不产生第二条观测。','引用核验')
for start,h in [(35,1),(42,3),(49,6)]:
 for j,k in enumerate(['availability','end','dz','wdHead','xhHead','wdFlow','xhFlow']):
  one('03',start+j,f'Case.follow → FollowUp[horizon={h}].'+k,'基准为观察基准，非参考。后6h另有调整时只保留时距、状态。','外键' if j==1 else '直接')
for start,g in [(65,'WDQ'),(69,'XHQ')]:
 one('03',start,'Case.reference → '+g+'.method','与工况的流量来源一致。','引用核验')
 for j,tag in enumerate(['原值','估算','规则补零'],1):
  one('03',start+j,'Case.step.at → '+g+'.method = '+tag,'按本案主窗口计数，排除窗口外后续读数。','派生核验')
for i,(k,tag) in enumerate([('Case.step','外键'),('Step.at','外键'),('Step.ordinal','直接'),('Step.at.time','引用核验'),('Step.role','直接'),('Step.dr','直接'),('Step.db','直接'),('Step.involves','外键'),('Step.membership','直接'),('Step.rank','直接'),('Event.change.gate','派生核验'),('Event.change.delta 的符号组合','派生核验'),('Change[WD].delta','派生核验'),('Change[XH].delta','派生核验')],1):
 one('04',i,k,'仅本次调整填写。无变化的闸还原为0。' if i>=10 else 'Step 主键由案、时刻组成，同一工况可反复引用。',tag)
rows[1:]=sorted(rows[1:],key=lambda x:(x[0],x[1]))
assert [(x[0],x[2]) for x in rows[1:]]==[(k,n) for k,d in [('02',H),('03',C),('04',J)] for n in d[0]]
table('历史三表字段映射.csv', rows)
table('本体词典.csv',[['模块','类型','标识','中文名称','父类或定义域','值域','基数','文件编号','定义与边界']]+[[mods[m],'类',k,c,p,'','',s,n] for k,(m,c,p,s,n) in classes.items()]+[[mods[classes[d][0]],'关系' if ob else '数据属性',k,c,d,r,card,s,n] for k,(d,c,r,card,s,n,ob) in properties.items()])
print(len(rows)-1)
