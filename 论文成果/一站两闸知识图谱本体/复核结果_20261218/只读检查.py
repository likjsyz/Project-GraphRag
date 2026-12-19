"""一站两闸本体 v1.0 独立检查。只读本体、附表和原始 CSV，输出至终端。"""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from collections import Counter
import csv
import hashlib
import sys

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT/'tmp/qhh_ontology_libs'))
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, XSD, OWL, DCTERMS
from pyshacl import validate
from owlrl import DeductiveClosure, OWLRL_Semantics

Q = Namespace('https://example.org/qhh/v1#')
I = Namespace('https://example.org/qhh/data/')
O, S, G = [Graph().parse(next(BASE.glob(n+'_*.ttl'))) for n in ('03','04','05')]

def read(f):
    with f.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))

def timestamp(val):
    return datetime.strptime(val, '%Y/%m/%d %H:%M') if '/' in val else datetime.fromisoformat(val)

def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def check_tables():
    entries = read(BASE/'附表/文件索引.csv')
    for entry in entries:
        f = ROOT/entry['项目相对路径']
        if not f.exists() or sha(f) != entry['SHA256']:
            print('与归档摘要不同',entry['编号'],entry['项目相对路径'])
    terms = read(BASE/'附表/本体词典.csv')
    keys = {e['编号'] for e in entries}
    mismatches = [(i,x['标识'],n) for i,x in enumerate(terms,2)
                  for n in x['文件编号'].split(',') if n not in keys]
    print('文件编号无法精确连接的词典行数',len(mismatches))
    for row in terms:
        actual = {n.zfill(2) if n.isdigit() else n for n in row['文件编号'].split(',')}
        want = {str(n).split()[0] for n in O.objects(Q[row['标识']], DCTERMS.source)}
        assert actual == want, row['标识']
    H = {h['condition_id']:h for h in read(ROOT/'information/历史工况表.csv')}
    C = read(ROOT/'information/历史调度案例表.csv')
    J = read(ROOT/'information/案例工况关联表.csv')
    originals = ROOT/'outputs/01a27985-2622-7141-8d53-663c14c014a6'
    for name in ['历史工况表.csv','案例工况关联表.csv']:
        assert sha(originals/name)==sha(ROOT/'information'/name)
    B = read(originals/'历史调度案例表.csv')
    assert [x['case_id'] for x in B] == [x['case_id'] for x in C]
    changes = Counter()
    for a,b in zip(C,B):
        assert list(a)==list(b)
        for k in a:
            if a[k] == b[k]: continue
            if k.endswith('时间') and timestamp(a[k])==timestamp(b[k]):
                changes['时间写法']+=1
            elif '变化_m' in k and Decimal(a[k])==Decimal(b[k]):
                changes['数值写法']+=1
            else: raise ValueError((a['case_id'],k,a[k],b[k]))
    print('案例表与初版差异',dict(changes))
    print('工况、案例、关联',len(H),len(C),len(J))
    window={r['condition_id'] for r in J}
    extras={c[f'后{h}h工况ID'] for c in C for h in (1,3,6)}-{''}
    included=window|extras
    ev = {k for k,r in H.items() if r['event_id']}
    print('依据案例窗口及可用终点取数，时刻、遗漏时刻、遗漏事件',len(included),len(H.keys()-included),len(ev-included))
    for name,rows in [('所有整点',list(H.values())),('案例参考点',[H[c['参考工况ID']] for c in C])]:
        for threshold in ('7.5','8.8'):
            above = [timestamp(h['工况时间']) for h in rows if Decimal(h['东山水位 (m)'])>Decimal(threshold)]
            print(name,'单纯高于',threshold,len(above),'其中非5至9月',sum(not 5<=t.month<=9 for t in above),'按年',dict(Counter(t.year for t in above)))
    for gate in ['武定门闸','秦淮新河闸']:
        col=gate+'流量来源'
        pairs=[(H[c['观察基准工况ID']][col], H[c['后6h工况ID']][col]) for c in C if c['后6h工况ID']]
        print(gate,'6小时可用、含估算、双原值',len(pairs),sum('估算' in p for p in pairs),pairs.count(('原值','原值')))

def graph_check():
    print('本体、约束、实例三元组',len(O),len(S),len(G))
    for kind in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty):
        all_terms=set(O.subjects(RDF.type,kind))
        used=set(G.objects(None,RDF.type)) if kind==OWL.Class else set(G.predicates())
        print(kind.split('#')[-1],len(all_terms),'未直接使用',sorted(str(x)[len(Q):] for x in all_terms-used))
    ok,report,msg=validate(G,shacl_graph=S,ont_graph=O,meta_shacl=True)
    print('原实例与约束元校验',ok)
    if not ok: print(msg[:1200])
    g=O+G
    DeductiveClosure(OWLRL_Semantics).expand(g)
    disjoint = [set(O.items(head)) for head in O.objects(None,OWL.members)]
    flags={s for s in G.subjects(RDF.type,None) if any(len(set(g.objects(s,RDF.type))&family)>1 for family in disjoint)}
    print('OWL RL 推导后同级互斥类冲突',len(flags))

def subgraph(*roots):
    # 取出边闭包。根集合中包括注入变更用到的外部对象。
    g=Graph()
    todo=[I[r] for r in roots]
    seen=set()
    while todo:
        s=todo.pop()
        if s in seen:continue
        seen.add(s)
        for p,o in G.predicate_objects(s):
            g.add((s,p,o))
            if isinstance(o,URIRef) and str(o).startswith(str(I)):todo.append(o)
    return g

def test_group(roots,tests):
    base=subgraph(*roots)
    def valid(g):
        return validate(g,shacl_graph=S,ont_graph=O)[0]
    assert valid(base), '未改动子图的基线必须通过'
    for tag,subject,prop,value,reason in tests:
        g=Graph()
        for triple in base:g.add(triple)
        a,p=I[subject],Q[prop]
        assert (a,p,None) in g
        g.remove((a,p,None))
        if value is not None:g.add((a,p,value))
        assert len(g-base)+len(base-g)>0
        print(tag,'未拦截' if valid(g) else '已拦截',reason,flush=True)

def negatives():
    number=lambda n:Literal(Decimal(n),datatype=XSD.decimal)
    text=lambda t:Literal(t,datatype=XSD.string)
    test_group(['R1','R2','R3','R4','R5','WDQ','log1046'],[
        ('A01','R1','period',None,'去掉梅雨期适用范围'),
        ('A02','R1Atom','lhs',I.WDQ,'以武定门流量比较东山水位限值'),
        ('A03','R1Limit','limitUnit',text('孔'),'水位阈值单位改为孔'),
        ('A04','higher','rhsMetric',I.demand,'以长江潮位与引水需求比较大小'),
        ('A05','lower','low',number('8.0'),'预降下界高于上界'),
        ('A06','R4XH','target',I.WD,'防倒灌两项关闸均指向武定门'),
        ('A07','src32_R5','source',I.file09,'市级条款挂到过程图'),
        ('A08','src08_R3','locator',text(''),'来源位置为空字符串'),
        ('A09','file08','validity',None,'年度预案缺适用期说明'),
        ('A10','R1Goal','goalMetric',None,'数值目标缺指标'),
        ('K01','R5Plan','goal',None,'阳性对照，方案去掉全部目标'),
        ('K02','R1WD','target',I.hub,'阳性对照，措施直接指向枢纽'),
        ('K03','R4','when',None,'阳性对照，规则没有根条件')])
    test_group(['CASE_202406261300','C202408190800','rain'],[
        ('B01','C202406261300','next',I.C202408190800,'下一工况跳至另一个连续段'),
        ('B02','CASE_202406261300','reference',I.C202408190800,'参考点换为窗口外工况'),
        ('B03','CASE_202406261300','baseline',I.C202406261300,'末次调整案的观察基准改成参考点'),
        ('B04','CASE_202406261300H6','end',I.C202406261800,'6小时终点换成1小时终点'),
        ('B05','CASE_202406261300H6','dz',number('3.2'),'6小时东山水位变化与两端读数不一致'),
        ('B06','C202406261300_WDCount','value',number('7.5'),'武定门记录为7.5孔'),
        ('B07','C202406261300_dsZ','metric',I.rain,'12个指标中以降雨替换东山实况水位'),
        ('B08','E202406261700XH','delta',Literal(99),'秦淮新河增开99孔'),
        ('B09','CASE_202406261300','mode',text('维持运行'),'有两次本次调整却被标为维持'),
        ('K04','E202406261700XH','delta',Literal(0),'阳性对照，逐闸变化量为0'),
        ('K05','C202406261300_WDUp','metric',I.WDDown,'阳性对照，工况内重复指标')])

if __name__=='__main__':
    if not __debug__:raise RuntimeError('请关闭 -O，以保留断言')
    check_tables()
    graph_check()
    negatives()
