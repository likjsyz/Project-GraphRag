"""Read-only intake, with temporary local cache. All primary records come from data/."""
import csv, datetime as dt, gzip, json, math, re, sys, zipfile
from collections import Counter
from pathlib import Path
from openpyxl import load_workbook

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
DATA=ROOT/'data'
R=DATA/'秦淮河相关数据'
H=R/'站点+水雨情'
TEMP=ROOT/'tmp'/'station_audit_16'
GATES=('武定门闸','秦淮新河闸')
CODES=('62702451','62702400')
T0=dt.datetime(1970,1,1)
HOUR=3600
def timekey(x):
    if isinstance(x,str):x=dt.datetime.fromisoformat(x.strip().replace('/','-'))
    return round((x-T0).total_seconds())
def date(t):
    return (T0+dt.timedelta(seconds=int(t))).isoformat(' ')
def number(x):
    if x is None or x=='':return None
    z=float(x)
    return z if math.isfinite(z) else None
def xl(f, sheet,cols):
    b=load_workbook(f,data_only=True,read_only=True)
    try:
        sh=b[sheet] if sheet else b.active
        rows=iter(sh.values)
        header=next(rows)
        if tuple(header[:len(cols)])!=cols:raise ValueError((f,sheet,header))
        for i,row in enumerate(rows,2):
            if isinstance(row[0],dt.datetime):
                yield (timekey(row[0]),i,*map(number,row[1:len(cols)]))
            elif any(v is not None for v in row):raise ValueError((i,row))
    finally:b.close()
def flat(f,code,cols):
    with f.open(encoding='utf-8-sig',newline='') as src:
        r=csv.reader(src);h=next(r);tk=h.index("TM");sc=h.index("STCD")
        idx=[h.index(k) for k in cols]
        for row in r:
            if row[sc]==code and row[tk]:
                yield (timekey(row[tk]),r.line_num,*(number(row[k]) for k in idx))
def by_hole(f,gate):
    # XLSX C 列为 Excel 日期序列，先用带类型的读取器校验时间、表头和列类型，再流式解码 XML。
    b=load_workbook(f,data_only=True,read_only=True)
    try:
        sh=b.active
        h,*samples=list(sh.iter_rows(max_row=4,values_only=True))
        assert h[:6]==('闸孔编号','站点编号','时间','启闭状态','开高','流量')
        assert all(isinstance(v[2],dt.datetime) for v in samples)
        epoch=timekey(b.epoch)
        num=sh.max_row
        assert len(b.worksheets)==1
    finally:b.close()
    rx=re.compile(rb'<row r="(\d+)"[^>]*>(.*?)</row>',re.S)
    cell=re.compile(rb'<c r="([ABCDEF])\d+"[^>]*>\s*<v>([^<]+)</v>')
    with zipfile.ZipFile(f) as z,z.open("xl/worksheets/sheet1.xml") as src:
        tail=b'';n=0
        while chunk:=src.read(2**20):
            block=tail+chunk
            k=block.rfind(b'</row>')+6
            if k<6:tail=block;continue
            block,tail=block[:k],block[k:]
            for m in rx.finditer(block):
                i=int(m[1]);n+=1
                if i==1:continue
                rec=dict(cell.findall(m[2]))
                if rec.get(b'B')!=b'8' or not rec.get(b'C'):raise ValueError((i,rec))
                t=round(float(rec[b'C'])*86400)+epoch
                vals=tuple(number(rec.get(c)) for c in [b'A',b'D',b'E',b'F'])
                if i<=4:assert (t,*vals)==(timekey(samples[i-2][2]),samples[i-2][0],*samples[i-2][3:6])
                yield t,i,*vals
        assert n==num,(f,n,num)
def snapshot(records,holes,key):
    # Collect complete status snapshots and deduplicate the repeated flow column, never sum it.
    groups={};bad=set();ct=Counter()
    for t,i,h,s,z,ll in records:
        ct['nrows']+=1
        if h is None or not 1<=h<=holes or h!=int(h):
            bad.add(t);continue
        g=groups.setdefault(t,{})
        row=(s,z,ll)
        if int(h) in g and g[int(h)][:3]!=row:bad.add(t)
        g[int(h)]=(*row,i)
    ct['times']=len(groups);ct['conflicts']=len(bad)
    for t,g in groups.items():
        if t in bad or len(g)!=holes:continue
        a=[g[j] for j in range(1,holes+1)]
        if any(v[0] not in (0,1) for v in a):continue
        ct['complete']+=1
        flows={v[2] for v in a if v[2] is not None}
        if len(flows)>1:ct['different']+=1
        if len(flows)==1:ct['common']+=1
        if len(flows)==1 and all(v[2] is not None for v in a):ct['all_equal']+=1
        if len(flows)==1 and next(iter(flows))!=0:ct['nonzero']+=1
        if len(flows)==1 and next(iter(flows))!=0 and any(v[0]==0 for v in a):ct['nonzero_with_off']+=1
        if len(flows)==1 and next(iter(flows))!=0 and all(v[0]==0 for v in a):ct['nonzero_with_all_off']+=1
        if any(v[1] is None for v in a):ct['no_height']+=1
        if any(v[0]==1 and v[1]==0 for v in a):ct['on_zero_height']+=1
        status=''.join(str(int(v[0])) for v in a)
        height=[v[1] for v in a]
        q=next(iter(flows)) if len(flows)==1 and all(v[2] is not None for v in a) else None
        yield t, min(v[3] for v in a),max(v[3] for v in a), status,height,q
    print(key,ct)
    (TEMP/(key+'.json')).write_text(json.dumps(ct),encoding='utf8')
def read(key):
    with gzip.open(TEMP/(key+'.gz'),'rt',encoding='utf8') as f:
        for line in f:yield json.loads(line)
def record(key,records):
    n=0;lo=10**12;hi=-10**12
    with gzip.open(TEMP/(key+'.gz'),'wt',compresslevel=1,encoding='utf8') as f:
        for row in records:
            n+=1;lo=min(row[0],lo);hi=max(row[0],hi)
            f.write(json.dumps(row,separators=(',',':'))+'\n')
    print(key,n,date(lo),date(hi),flush=True)
if __name__=='__main__':
    TEMP.mkdir(exist_ok=True,parents=True)
    mode=sys.argv[1]
    if mode in ('0','1'):
        j=int(mode)
        record('gx'+mode,snapshot(by_hole(R/(GATES[j]+'历史工情.xlsx'),j),[6,12][j],'gx'+mode))
    if mode=='gw':
        record('gw',snapshot(flat(DATA/'武定门闸工情监测数据表.csv',CODES[0],['HLNO','QBZT','KG','LL']),6,'gw'))
    if mode=='main':
        for j,g in enumerate([*GATES,'东山']):
            record('b'+str(j),xl(DATA/'工程调度数据.xlsx',g,('时间','闸上水位','闸下水位','总过闸流量') if j<2 else ('时间','水位','流量')))
        record('sample',xl(DATA/'东山水位_两闸水位总流量_完整样本.xlsx',None,('时间','东山水位','武定门闸上水位','武定门闸下水位','武定门闸总流量','秦淮新河闸上水位','秦淮新河闸下水位','秦淮新河闸总流量')))
    if mode=='csv':
        record('east',flat(H/'河道水情.csv','62702350',['Z']))
        for j,g in enumerate(GATES):
            for p,name in [(R/(g+'历史水情.csv'),'hist'),(H/'堰闸水情.csv','weir')]:
                record(name+str(j),flat(p,CODES[j],['UPZ','DWZ','TGTQ']))
        record('tide',flat(H/'潮位水情.csv','60116200',['TDZ']))
        record('rain',flat(H/'雨情.csv','62702350',['DRP','INTV']))
