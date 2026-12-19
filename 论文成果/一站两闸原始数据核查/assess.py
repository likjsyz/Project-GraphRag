"""用已知流量做分周留出检验，只输出诊断值，不填补缺测。"""
from audit import *
raw,refs,pairs,rows,issues=pickle.load((TEMP/'aligned.pkl').open('rb'))
fields=['观测时间','东山水位','东山3小时净涨幅','武定门闸上水位','武定门闸下水位','武定门水位差','武定门开启孔数（码1计数）','武定门总过闸流量','秦淮新河闸上水位','秦淮新河闸下水位','秦淮新河水位差','秦淮新河开启孔数（码1计数）','秦淮新河总过闸流量','东山前3小时降雨量','南京潮位','南京3小时潮位变化']
water=[1,2,3,4,5,8,9,10]
core=water+[6,11]
environ=[13,14,15]
flow=[7,12]
source={'gw':'武定门 2023 监测表','gx0':'武定门 2024 工情表','gx1':'秦淮新河工情表','b0':'工程调度数据 · 武定门闸','b1':'工程调度数据 · 秦淮新河闸','weir0':'堰闸水情 · 62702451','weir1':'堰闸水情 · 62702400'}
def ready(r,keys):return all(r[i] is not None for i in keys)

def stats(obs):
    if not obs:return [0,0,None,None,None,None,None,None]
    vals=np.asarray(obs)
    errors=np.abs(vals[:,2]-vals[:,1])
    total=abs(vals[:,1]).sum()
    return [len(obs),len(set(int(t)//86400 for t in vals[:,0])),round(float(errors.mean()),3),
            round(float(np.median(errors)),3),round(float(np.percentile(errors,90)),3),
            round(float(errors.max()),3), round(float(errors.sum()/total*100),2) if total else None,
            int(sum(errors<=1e-6))]
def test(gate,limit):
    obs=defaultdict(list)
    for src,arr in refs[gate].items():
        # 站、工情文件分层，不跨两种武定门工情表训练。
        subset=[v for v in arr if v[1]<=limit]
        a=np.asarray([[t,u,d,u-d,n,h,q] for t,lag,u,d,n,h,q,*_ in subset],dtype=float)
        ts=a[:,0].astype('int64')
        days=ts//86400;weeks=(days+3)//7
        for idx,(t,u,d,diff,n,h,q) in enumerate(a):
            mask=(weeks!=weeks[idx])&(abs(ts-t)>3*86400)
            if len(set(days[mask]))<5:continue
            obs['中位数'].append([t,q,float(np.median(a[mask,6]))])
            for name,features in [('同源近邻',[1,2,3,4]),('近邻加开高',[1,2,3,4,5])]:
                X=a[:,features]
                std=np.std(X[mask],axis=0);std[std<1e-8]=1.
                dist=np.sqrt((((X-X[idx])/std)**2).sum(axis=1))
                train=np.flatnonzero(mask)
                best={}
                for k in train[np.argsort(dist[train],kind='stable')]:
                    best.setdefault(days[k],k)
                    if len(best)==5:break
                guess=float(np.median(a[list(best.values()),6]))
                obs[name].append([t,q,guess])
                if name=='同源近邻':
                    obs['近邻非零' if q else '近邻原值为零'].append([t,q,guess])
                    obs['近邻08时外' if t%86400!=28800 else '近邻08时'].append([t,q,guess])
                    obs['近邻'+src].append([t,q,guess])
                    # 仅使用同类工况的保守邻域，检验是否存在小部分误差较低的可复用场景
                    narrow={}
                    for k in train[np.argsort(dist[train],kind='stable')]:
                        if a[k,4]!=n or np.sign(a[k,3])!=np.sign(diff):continue
                        if abs(u-a[k,1])>.250001 or abs(d-a[k,2])>.250001 or abs(diff-a[k,3])>.150001:continue
                        narrow.setdefault(days[k],k)
                        if len(narrow)==5:break
                    if len(narrow)>=3:
                        obs['限定相似度'].append([t,q,float(np.median(a[list(narrow.values()),6]))])
    return {k:stats(v) for k,v in obs.items()}

def assess():
    R={'fields':fields,'raw':raw,'source':source,'proxy':{},'cv':[],'counts':[],'examples':[]}
    for j in (0,1):
        for (src,lag),tt in sorted(pairs[j].items()):
            # 按时间严格同秒及仅提前1~300秒，两个集合互斥
            R['proxy'][source[src]+' / '+('早1–300秒' if lag else '同秒')]=stats([[t,q,p] for t,gt,q,p,*_ in tt])
            if lag==0:
                t,gt,q,p,k,n,i,end=max(tt,key=lambda x:abs(x[2]-x[3]))
                R['examples'].append([source[src],date(t),q,p,n,i,end])
        for limit in [0,300]:
            src=[v for group in refs[j].values() for v in group if v[1]<=limit]
            cv=test(j,limit)
            R['cv'].append([GATES[j],limit,len(src),len(set(v[0]//86400 for v in src)),cv])
        raw[j]['同刻匹配']=sum(len(val) for (src,lag),val in pairs[j].items() if not lag)
    base=set()
    count=Counter()
    details=[]
    source_summary=defaultdict(list)
    for r,m in rows:
        iso=date(r[0]);yr=iso[:4]
        relaxed=[iso,*r[1:]]
        strict=relaxed.copy()
        for j,ix in enumerate((6,11)):
            if m[j][0]!=0:strict[ix]=None
        if ready(strict,core):
            base.add(r[0])
            for j,ix in enumerate(flow):
                if strict[ix] is None and m[j][2] is not None:count[f'proxy{j}']+=1
                if strict[ix] is not None and r[0]%86400==28800:count[f'8am{j}']+=1
        for lag,x in enumerate((strict,relaxed)):
            key='宽松' if lag else '同刻'
            for group in ['全部',yr]:
                source_summary[(group,key)].append(x)
                if ready(x,core):source_summary[(group,key+'核心')].append(x)
        if ready(relaxed,core):
            details.append([*relaxed,*[a[0] for a in m],*[a[2] for a in m],*[source[a[1]] for a in m],*[a[3] for a in m],
                            *[a[4] for a in m],*[a[5][1] if a[5] else None for a in m]])
    flags=[('主水情',water),('双闸工情',[6,11]),('主水情及双闸工情',core),
           ('核心及武定门流量',core+[7]),('核心及新河流量',core+[12]),('核心及两闸流量',core+flow),
           ('核心及累计降雨',core+[13]),('核心及潮位',core+[14]),('主水情及雨潮',water+environ),
           ('16项全有',list(range(16))),('两闸总流量同有',flow),('仅武定门水情工情及流量',[3,4,6,7]),('仅新河水情工情及流量',[8,9,11,12])]
    R['summary']={}
    for (yr,mode),rs in source_summary.items():
        fields0=[]
        for i in range(16):
            vs=[r for r in rs if r[i]!=None]
            fields0.append([len(vs),vs[0][0] if vs else None,vs[-1][0] if vs else None,sorted(set(r[0][:4] for r in vs)),sum(r[i]==0 for r in vs)])
        R['summary'].setdefault(yr,{})[mode]={'n':len(rs),'fields':fields0,'counts':{k:sum(ready(v,idx) for v in rs) for k,idx in flags}}
    R['evidence']=dict(count)
    R['eastQC']=issues
    # 检验原始流量缺口的前后同闸整点是否齐备，限制在核心样本的缺口
    for j in (0,1):
        k=str(j)
        all_q={t:q for name in ('b'+k,'hist'+k,'weir'+k) for t,n,u,d,q in read(name) if q!=None}
        holes=base-set(all_q)
        R['raw'][j]['相邻整点可插值']=sum(t-3600 in all_q and t+3600 in all_q for t in holes)
        R['raw'][j]['等间隔可回测']=sum(t-3600 in all_q and t+3600 in all_q for t in all_q if t%3600==0)
        assert all(row[5 if not j else 8]==all_q[row[0]] for row in read('sample'))
    a=R['summary']['全部']['同刻']
    assert len(base)==a['counts']['主水情及双闸工情']
    assert len(details)==R['summary']['全部']['宽松']['counts']['主水情及双闸工情']
    assert len(set(r[0] for r in details))==len(details)
    print('严格/宽松',a['counts'],R['summary']['全部']['宽松']['counts'])
    print('严格核心',R['summary']['全部']['同刻核心']['fields'])
    print(R['cv'],R['proxy'],dict(count))
    print([(o['相邻整点可插值'],o['等间隔可回测']) for o in R['raw']])
    (OUT/'核查指标.json').write_text(json.dumps(R,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
    (TEMP/'view.json').write_text(json.dumps(details,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')

if __name__=='__main__':assess()
