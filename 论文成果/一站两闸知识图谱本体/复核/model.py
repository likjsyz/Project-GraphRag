from sources import *
from rdflib import Namespace,Graph,Literal,URIRef,BNode
from rdflib.namespace import SH,OWL,RDF,RDFS,XSD,DCTERMS
from rdflib.collection import Collection
Q=Namespace('https://example.org/qhh/v1#')
I=Namespace('https://example.org/qhh/data/')
def graph():
 g=Graph()
 for prefix,ns in [('qh',Q),('ex',I),('sh',SH),('dct',DCTERMS)]:g.bind(prefix,ns)
 return g
onto=graph(); shapes=graph()
def put(g,s,p,o):g.add((s,p,o))
def record(s,p,o):put(onto,s,p,o)
def sh(s,p,o):put(shapes,s,p,o)
def zh(x):return Literal(x,lang='zh')
record(Q.ontology,RDF.type,OWL.Ontology)
record(Q.ontology,OWL.versionInfo,Literal('1.0'))
record(Q.ontology,RDFS.label,zh('秦淮河一站两闸调度知识本体'))
mods={'A':'工程、站点与河网','B':'指标与历史工况','C':'规则条件与时段','D':'方案、目标与权限','E':'历史案例与变化','F':'来源与过程记录'}
# 模块 类名 中文名 父类 来源 定义及边界
classblock="""
A Entity 领域实体 - M1 统一标识及中文标签的公共父类
A Subject 指标对象 Entity 23,40,41 可承载指标的地理对象、设施或站点
A River 河流 Subject 07,23 指标可引用水体，流向需另有证据
A Hub 枢纽 Subject 41 仅作组成背景，不能替代节制闸
A Gate 节制闸 Subject 05,40,41 仅武定门与秦淮新河两闸可作为调度目标对象
A Hole 闸孔 Subject 05,14,16 由闸和孔号共同标识，上下扉不重复计孔
A Station 监测站 Subject 23,15,17 按编码区分东山水位站与闸测站，另留外部条件站
A Parameter 工程参数 Entity 05,41 带来源时点的参数断言，允许不同版本并存
B Metric 指标定义 Entity 02,13,23,43 对象、位置、量名、单位、时间口径的组合
B Snapshot 历史工况 Entity 02 一个本地整点的一站两闸联合状态
B Reading 指标取值 Entity 02,14,15,17,24 同类指标可有多条原始记录，区分观测、估算、预报与派生
C Rule 调度规则 Entity 08,13,32,39,47 文档某版本中可独立判定的一条分支
C Period 适用时段 Entity 32,39 日历或业务期，梅雨期按年核实
C Expression 条件表达式 Entity 08,32 条件组及原子条件的共同父类
C Group 条件组 Expression 08,32,39 按逻辑算子组织可嵌套的子条件
C Atom 原子条件 Expression 08,13,32 一个指标和一个有类型的右项比较
C Limit 控制指标值 Entity 08,32 限值带业务角色和条款，区分警戒、控制与保证等
D Plan 调度方案 Entity 08,32,L2 某规则结论的措施组合，保留整体上下文
D Action 规定措施 Entity 08,32,39 面向一座闸的规范或候选动作，保留程度、时机、语气
D Goal 调度目标 Entity 08,32,L2 意图或目标区间，与触发条件及实际变化分离
D Agency 机构 Entity 08,42 限定在原文授权事项内的单位
E Case 历史案例 Entity 03,M1 调整或维持过程，含主窗口与参考锚点
E Step 案例工况关联 Entity 04,M1 某一时刻在特定案例中的次序、角色和事件归属
E Event 开孔变化事件 Entity 02,M1 相邻整点的开孔数非零变化，时间记在后一点
E Change 单闸变化 Entity 02,04 一个事件对一座闸的非零孔数差
E FollowUp 后续观测 Entity 03,M1 相对观察基准的一个时距，允许没有可用终点
F Source 来源文件 Entity 35,37,45 以内容摘要去重的文件版本，记录原路径
F Evidence 证据片段 Entity 02,08,09,32 可定位到条款、图元或源记录的最小出处
F Log 过程记载 Entity 09,10,11,42,44 具体场次的报告、通知、建议或执行记录，保留语气
"""
# 定义域 谓词 标签 值域 基数 来源 语义
props="""
Entity evidence 据自 Evidence * 02,08,32 直接证据，子项可经有向结构回到父项查证
Subject onRiver 所在河流 River * 07,23,41 位置关系，不传播控制关系
Gate partOf 隶属枢纽 Hub ? 41 同名枢纽与单闸分离
Gate referenceStation 调度参考站 Station * 08,32 通过条款和东山指标建立，区别于闸测站
Station monitors 监测闸 Gate ? 15,17,23 仅用于有编码对照的闸站
Gate hasHole 包含闸孔 Hole * 14,16 按原孔号建档
Gate hasParameter 具有参数 Parameter * 05,41 工程配置随资料版本存储
Metric about 指标对象 Subject 1 02,23,32 具体测点未明时挂河流并标待核
Snapshot reading 包含取值 Reading + 02 同一时刻同一规范指标最多一条
Snapshot next 下一工况 Snapshot ? 02,M1 仅同段且相差一小时，不声明传递性
Snapshot event 检出事件 Event ? 02 当小时有非零开孔差时存在
Reading metric 取值指标 Metric 1 02,43 连接到对象、量名与单位
Rule period 适用时段 Period * 32 业务期和文件有效期分别判断
Rule when 触发条件 Expression 1 08,32 一条分支恰一根表达式
Group term 子条件 Expression + 08,32 禁环，AND与OR至少两项，NOT恰一项
Atom lhs 左指标 Metric 1 08,32 包含观测或预报时态
Atom rhsMetric 右指标 Metric ? 32 同基面同单位可比，如潮位和内河水位
Atom limit 引用阈值 Limit ? 08,32 与右指标、类别常量互斥
Rule yields 对应方案 Plan 1 08,32 同一条件下的多闸联合结论
Plan action 包含措施 Action + 08,32 一条涉及两闸时分开保存两项措施
Action target 作用于 Gate 1 08,32 禁止把枢纽或泵站填到该位置
Action priorityOver 优先于 Action * 08,32 仅同方案显式优先，不能推成实际时间
Action before 规定先于 Action * 39 仅逐字支持的严格顺序，非全局顺序
Plan goal 追求目标 Goal + 08,32 可同时有定性与数值目标
Goal goalMetric 目标指标 Metric ? 08,32 数值型目标指定指标
Goal bound 目标限值 Limit ? 08,32 可复用阈值，比较方向另存
Plan decidedBy 决定方 Agency * 08 限原文件、原事项
Plan organizedBy 组织实施方 Agency * 08 不能据此推知某次指令签发人
Case reference 决策参考 Snapshot 1 03 仅为归纳的参考点
Case baseline 观察基准 Snapshot 1 03 后续变化量起点
Case step 包含步骤 Step + 04 关系实例化便于复用
Step at 对应工况 Snapshot 1 04 角色与时序挂在关联上
Step involves 关联事件 Event ? 04 与工况的事件一致，另读归属
Event change 包含单闸变化 Change + 02 一闸一项，最多两项
Change gate 变化对象 Gate 1 02 独立保留符号
Case follow 后续观察 FollowUp + 03 三个时距各一项
FollowUp end 终点工况 Snapshot ? 03 允许在主窗口外
Evidence source 所属文件 Source 1 37,45 回到原件
Log mentions 涉及闸 Gate * 09,10,11 明确涉及的具体工程
Log alignedTo 待核对事件 Event * 09,10 时间候选关联不证明执行因果
"""
attrs="""
Entity name 名称 string ? 23 规范显示名
Subject alias 别名 string * 23,40 仅作检索线索
Gate deviceCode 工情侧编号 string ? 14,16 与测站编码分开
Gate function 工程任务 string * 40,41 说明性用途，不产生操作义务
Hole number 孔号 string 1 14,16 保留前导零
Station stcd 站码 string 1 23 字符串，按编码体系限定
Station sttp 站类 string 1 23 ZZ、DD、TT等
Station datum 站点基面 string ? 23 DTMNM，未经核验不替代单次数据基面
Station longitude 经度 decimal ? 23 原坐标，经度在前
Station latitude 纬度 decimal ? 23 原坐标，纬度在后
Parameter quantity 参数名 string 1 05,41 设计排洪能力、总孔数、单孔净宽等
Parameter magnitude 参数值 decimal 1 05,41 设计值与观测值分开
Parameter paramUnit 参数单位 string 1 05,41 孔、m、m³/s
Metric kind 量名 string 1 02,13 水位、涨幅、水位差、开孔数、流量、降雨、引水要求等
Metric position 位置 string ? 02,43 闸上、闸下、东山等
Metric unit 指标单位 string 1 02,43 m、m³/s、孔、类别或待核
Metric basis 时间口径 string 1 02,13 实况、过去3小时差、预报、未来三日最大等
Snapshot time 工况时间 dateTime 1 02 本地整点
Snapshot segment 连续段 string 1 02 不跨段建边
Snapshot row 原表行号 integer 1 02,M2 工作簿工况明细
Snapshot recomputable 涨幅可复算 boolean 1 02 连续四个整点才为真
Reading value 数值 decimal ? 02 不用零表示缺测
Reading category 类别值 string ? 14 分类型指标使用
Reading method 来源方式 string 1 02 原值、估算、规则补零、表载、派生、预报等
Reading rawTag 原来源标签 string ? 02 保留估算子类型
Reading revised 估值更新 boolean ? 02 相对来源记录
Reading warning 质量提示 string ? 02 原样保留待核原因
Reading issued 预报发布时间 dateTime ? 13 不以未来实况替代
Reading validFrom 有效起点 dateTime ? 13,14 原始读数可记采样时间，预报必须给有效窗
Reading validTo 有效终点 dateTime ? 13 预报截止
Reading levelDatum 数据基面 string ? 23,32 缺失需核对
Rule ruleType 知识性质 string 1 08,13,32,39 市级方案、年度预案、研究方案、业务图等
Rule scope 适用场景 string 1 08,32 保留水情、工程与适用事项
Rule status 核验状态 string 1 08,13,32 原文已定位、待核或研究参考，均不证明当前有效
Rule context 外部上下文 string ? 08,32,39 其他工程或前置要求
Period definition 期别依据 string 1 32 时间区间与年度认定依据
Group logic 逻辑算子 string 1 08,32 AND、OR、NOT
Atom comparator 比较符 string 1 08,32 GT、GE、LT、LE、EQ、IN
Atom literal 类别常量 string ? 13,32 引水需求、雨量等级等，等级序需有字典
Limit purpose 阈值角色 string 1 08,32 警戒、保证、防洪控制等
Limit amount 阈值 decimal 1 08,32 数值与单位共同解释
Limit limitUnit 阈值单位 string 1 08,32 需与指标单位一致
Limit datumRef 限值基面 string ? 08,32 高程基面
Plan planType 方案类别 string 1 08,32 防倒灌、预降、排洪等
Action verb 动作 string 1 08,32 开闸排水、关闸等
Action modal 原文限定 string 1 08,32 应、适时、及时、视情等
Action setting 规定控制量 string ? 09,32 仅原文明确时填写，包含量名与单位
Goal objective 目的 string 1 08,32 可纯定性
Goal targetOp 目标比较 string ? 08,32 LE、区间等
Goal low 目标下界 decimal ? 08,32 与目标指标同单位
Goal high 目标上界 decimal ? 08,32 与目标指标同单位
Goal approximate 近似 boolean ? 08,32 左右不指定人为容差
Case caseClass 案例类别 string 1 03 典型、特殊补充
Case mode 调度类型 string 1 03 主动调整、维持运行
Case direction 调度方向 string 1 03 增开、减开、维持、一增一减
Case reason 补充原因 string ? 03 过程筛选说明
Case warningFlow 流量待核 boolean 1 03 主窗口内有提示
Case reversal 反转指标 string ? 03 原文指标名称
Case mixed 复合水情 boolean ? 03 维持案例适用
Case preOther 前段有调整 boolean 1 03 参考前3小时
Case postOther 后段有调整 boolean 1 03 基准后3小时
Step ordinal 时序编号 integer 1 04 从1开始
Step role 阶段 string 1 04 六类关系标签
Step dr 参考偏移 integer 1 04 小时
Step db 基准偏移 integer 1 04 小时
Step membership 事件归属 string ? 04 本次调整、其他调整、窗口起点既有变化
Step rank 本次调整序号 integer ? 04 仅主事件
Change delta 孔数差 integer 1 02 后值减前值，非零
FollowUp horizon 观察时距 integer 1 03 小时，1、3、6
FollowUp availability 观测状态 string 1 03 无其他调整、另有调整、观测不足
FollowUp dz 东山水位变化 decimal ? 03 m
FollowUp wdHead 武定门水位差变化 decimal ? 03 m
FollowUp xhHead 新河水位差变化 decimal ? 03 m
FollowUp wdFlow 武定门流量变化 decimal ? 03 m³/s
FollowUp xhFlow 新河流量变化 decimal ? 03 m³/s
Source path 项目相对路径 string + 45 副本可有多路径
Source digest 内容摘要 string 1 35,45 SHA-256
Source version 文号或版本 string ? 08,32,45 正文优先于文件名
Source validity 适用期限说明 string ? 08,32 缺失不推为长期有效
Evidence locator 定位 string 1 02,08,09,32 章节、页、行、主键或SVG元素ID
Evidence excerpt 证据摘记 string ? 08,32 简记或原文
Log logType 记载类型 string 1 09,10,42 报告、建议、通知、操作日志分开
Log stamp 原始时间表达 string 1 09,10 不强行补全日期或分钟
Log message 记载内容 string 1 09,10 保留动作、对象、流量和开高原义
"""
classes={};properties={}
def annotate(k,cn,src,desc):
 record(Q[k],RDFS.label,zh(cn));record(Q[k],RDFS.comment,zh(desc))
 for s in src.split(','):
  assert s in files,s
  record(Q[k],DCTERMS.source,Literal(s+' '+files[s].name))
for line in classblock.strip().splitlines():
 m,k,cn,parent,src,desc=line.split(' ',5)
 assert k not in classes
 classes[k]=(m,cn,parent,src,desc)
 record(Q[k],RDF.type,OWL.Class)
 if parent!='-':record(Q[k],RDFS.subClassOf,Q[parent])
 annotate(k,cn,src,desc)
 sh(Q[k+'Shape'],RDF.type,SH.NodeShape); sh(Q[k+'Shape'],SH.targetClass,Q[k])
for parent in classes:
 subs=[Q[k] for k,c in classes.items() if c[2]==parent]
 if len(subs)>1:
  u=BNode(); h=BNode();record(u,RDF.type,OWL.AllDisjointClasses);record(u,OWL.members,h);Collection(onto,h,subs)
for obj,lines in [(True,props),(False,attrs)]:
 for line in lines.strip().splitlines():
  dom,k,cn,rng,card,src,note=line.split(' ',6)
  assert k not in properties and k not in classes and dom in classes and (not obj or rng in classes),line
  properties[k]=(dom,cn,rng,card,src,note,obj)
  r=Q[rng] if obj else XSD[rng]
  record(Q[k],RDF.type,OWL.ObjectProperty if obj else OWL.DatatypeProperty)
  record(Q[k],RDFS.domain,Q[dom]);record(Q[k],RDFS.range,r);annotate(k,cn,src,note)
  p=Q[k+'Spec'];sh(Q[dom+'Shape'],SH.property,p);sh(p,SH.path,Q[k])
  sh(p,SH['class'] if obj else SH.datatype,r)
  if card in ('1','+'):sh(p,SH.minCount,Literal(1))
  if card in ('1','?'):sh(p,SH.maxCount,Literal(1))
for k,vs in {'horizon':[1,3,6],'logic':['AND','OR','NOT'],'comparator':['GT','GE','LT','LE','EQ','IN'],'role':['调度前工况','决策参考工况','调度执行工况','调整间隔工况','调度后工况','维持运行工况'],'availability':['无其他调整','另有调整','观测不足'],'mode':['主动调整','维持运行'],'membership':['本次调整','其他调整','窗口起点既有变化']}.items():
 h=BNode();Collection(shapes,h,[Literal(x,datatype=XSD[properties[k][2]]) for x in vs]);sh(Q[k+'Spec'],SH['in'],h)
sh(Q.changeSpec,SH.maxCount,Literal(2))
shapes.set((Q.followSpec,SH.minCount,Literal(3)));sh(Q.followSpec,SH.maxCount,Literal(3))
sh(Q.ordinalSpec,SH.minInclusive,Literal(1))
for typ,keys in [('Atom',['rhsMetric','limit','literal']),('Reading',['value','category'])]:
 h=BNode();arr=[]
 for k in keys:
  p=BNode();n=BNode();sh(n,SH.property,p);sh(p,SH.path,Q[k]);sh(p,SH.minCount,Literal(1));arr.append(n)
 Collection(shapes,h,arr);sh(Q[typ+'Shape'],SH.xone,h)
for typ,key in [('Rule','evidence'),('Parameter','evidence'),('Case','evidence'),('Snapshot','evidence'),('Log','evidence')]:
 p=BNode();sh(Q[typ+'Shape'],SH.property,p);sh(p,SH.path,Q[key]);sh(p,SH.minCount,Literal(1))
def check(typ,msg,where):
 n=BNode();sh(Q[typ+'Shape'],SH.sparql,n);sh(n,SH.message,zh(msg))
 sh(n,SH.select,Literal('PREFIX qh: <'+str(Q)+'> SELECT $this WHERE { '+where+' }'))
check('Change','变化量不能为零','$this qh:delta 0 .')
check('Group','组无环且算子元数正确','''{ $this qh:term+ $this } UNION
{ $this qh:logic ?op ; qh:term ?x . FILTER (?op != "NOT") FILTER NOT EXISTS { $this qh:term ?y FILTER (?x != ?y) } }
UNION { $this qh:logic ?op ; qh:term ?x, ?y . FILTER (?op = "NOT" && ?x != ?y) }''')
check('Case','同一案的时距不得重复','$this qh:follow ?a, ?b . ?a qh:horizon ?k . ?b qh:horizon ?k . FILTER (?a != ?b)')
check('FollowUp','可用项必须完整，不可用项不得存终点或变化值','''$this qh:availability ?s ; qh:horizon ?h .
 BIND ((?s = "观测不足" || (?h = 6 && ?s = "另有调整")) AS ?blank)
 FILTER ((?blank && EXISTS { $this (qh:end|qh:dz|qh:wdHead|qh:xhHead|qh:wdFlow|qh:xhFlow) ?v }) ||
 (!?blank && NOT EXISTS { $this qh:end ?e ; qh:dz ?z ; qh:wdHead ?a ; qh:xhHead ?b ; qh:wdFlow ?c ; qh:xhFlow ?d }))''')
check('Step','执行工况、本次调整与本次序号必须一致','''$this qh:role ?r .
 FILTER ((?r = "调度执行工况") != EXISTS { $this qh:membership ?m FILTER (?m = "本次调整") } ||
 (?r = "调度执行工况") != EXISTS { $this qh:rank ?n } ||
 (?r = "调度执行工况" && NOT EXISTS { $this qh:involves ?e }))''')
check('Plan','优先或先后关系须在本方案内且各自无环','''$this qh:action ?a . ?a (qh:before+|qh:priorityOver+) ?b .
 FILTER (?a = ?b || NOT EXISTS { $this qh:action ?b })''')
check('Step','步骤必须与所指工况的事件一致','''{ $this qh:at/qh:event ?e . FILTER NOT EXISTS { $this qh:involves ?e } }
 UNION { $this qh:involves ?e . FILTER NOT EXISTS { $this qh:at/qh:event ?e } }''')
for t,via,key,msg in [('Event','change','gate','同事件各闸最多一项变化'),('Snapshot','reading','metric','工况内指标唯一'),('Case','step','at','案例内工况唯一'),('Case','step','ordinal','案例内序号唯一')]:
 check(t,msg,f'$this qh:{via} ?a, ?b . ?a qh:{key} ?k . ?b qh:{key} ?k . FILTER (?a != ?b)')
shapes.set((Q.readingSpec,SH.minCount,Literal(12)));sh(Q.readingSpec,SH.maxCount,Literal(12))
def export():
 for name,g in [('03_本体.ttl',onto),('04_约束.ttl',shapes)]:
  g.serialize(OUT/name,format='turtle');assert len(Graph().parse(OUT/name))==len(g)
 print(len(classes),len(props.strip().splitlines()),len(attrs.strip().splitlines()))
if __name__=='__main__':export()
