"""核对一站两闸 16 项数据。原件不变，所有流量验证结果与原始流量隔离。"""
from read_raw import *
from collections import defaultdict
from bisect import bisect_right
import numpy as np
import pickle

def combine(keys,cols,water):
    # 每项字段独立合并。有两个不同的非空值或水位超出审查线，标记待核；不擅自选取一方。
    store={};bad=set();audit=Counter();observed={}
    for key in keys:
        for row in read(key):
            t,n=row[:2]
            if t not in store:store[t]=[None]*cols
            z=store[t]
            for j,v in enumerate(row[2:2+cols]):
                if v is None:continue
                if j<water and abs(v)>20:
                    bad.add((t,j));audit['异常行']+=1
                if z[j] is None:
                    z[j]=v
                    if j==2:observed[t]=(key,n)
                elif abs(v-z[j])>1e-6:bad.add((t,j));audit['冲突行']+=1
    for t,j in bad:
        store[t][j]=None
        if j==2:observed.pop(t,None)
    audit['待核字段']=len(bad)
    audit['整点待核字段']=sum(t%HOUR==0 for t,j in bad)
    return store,audit,observed

def lookup(T,t):
    k=bisect_right(T,t)
    if k and t-T[k-1]<=300:return T[k-1]
    return None

def run_gate(j):
    k=str(j)
    sources=['gw','gx0'] if j==0 else ['gx1']
    G={};gc={}
    for source in sources:
        gc[source]=json.loads((TEMP/(source+'.json')).read_text())
        for t,i,end,s,hs,q in read(source):
            assert t not in G
            G[t]=(source,i,end,s,hs,q)
    T=sorted(G)
    S,audit,observed=combine(['b'+k,'hist'+k,'weir'+k],3,2)
    M={};extra=[];candidates=[];rawcounts=Counter()
    refs=defaultdict(list);all_pairs=defaultdict(list);summaries={}
    # 去重后的总流量。独立于另一闸、东山和整点限制。
    for t,(u,d,q) in S.items():
        if q is None:continue
        src,n=observed[t]
        rawcounts[src]+=1
        if src.startswith('weir'):extra.append([date(t),q,n])
        gt=lookup(T,t)
        if gt is None:continue
        source,i,end,s,hs,proxy=G[gt]
        if proxy is not None:
            all_pairs[(source,int(gt<t))].append([t,gt,q,proxy,src,n,i,end])
        if u is not None and d is not None:
            refs[source].append([t, t-gt, u,d,s.count('1'),sum(hs),q,proxy,src,n,i,end])
    for source in sources:
        z=gc[source]
        z.update({'min':date(min(t for t in G if G[t][0]==source)), 'max':date(max(t for t in G if G[t][0]==source))})
        vals=[(t,a[5]) for t,a in G.items() if a[0]==source and a[5] is not None]
        z['同刻候选']=sum(t not in observed for t,q in vals)
        z['缺口中整点候选']=sum(t not in observed and t%3600==0 for t,q in vals)
        z['缺口中整点非零']=sum(t not in observed and t%3600==0 and q!=0 for t,q in vals)
    for t in {v for v in S if not v%HOUR}|{((v+3599)//3600)*3600 for v in G if (-v)%3600<=300}:
        u,d,q=S.get(t,[None]*3);gt=lookup(T,t)
        if gt is not None:
            source,i,end,s,hs,proxy=G[gt]
            wr=(s.count('1'),t-gt,source,proxy,i,end)
        else:wr=(None,)*6
        M[t]=(u,d,None if u is None or d is None else round(u-d,4),wr[0],q,*wr[1:],observed.get(t))
    raw={'水情':dict(audit),'原始流量':dict(rawcounts),'原始工情':gc,'额外':extra,
         '原始水情有效':[sum(a[j] is not None for a in S.values()) for j in range(3)],
         '原始水情时刻':len(S),'原始水情开始':date(min(S)),'原始水情结束':date(max(S)),
         '整点流量':sum(q is not None and not t%3600 for t,(u,d,q) in S.items())}
    print(GATES[j],{k:v for k,v in raw.items() if k not in ['额外','原始工情']},flush=True)
    print([(k,len(a),sum(not x[1] for x in a)) for k,a in refs.items()])
    with (TEMP/('g'+k+'.pkl')).open('wb') as f:pickle.dump((raw,refs,all_pairs,M),f,protocol=5)

def assemble():
    east,issues,_=combine(['b2','east'],1,1)
    A=sorted(t for t,h in east.items() if t%HOUR==0 and h[0]!=None)
    rain={t:v for t,i,v,span in read("rain") if span==1 and v is not None and v>=0}
    tide={t:v for t,i,v in read("tide") if v is not None}
    raw,refs,pairs,G=zip(*(pickle.load((TEMP/('g'+str(j)+'.pkl')).open('rb')) for j in range(2)))
    print('east',len(east),issues,len(A),date(A[0]),date(A[-1]),'rain',len(rain),'tide',len(tide))
    print('coverage',[(len(g),len(set(A)&set(g))) for g in G])
    yieldrows=[]
    for t in A:
        z=east[t][0];z0=east.get(t-10800,[None])[0];dz=round(z-z0,5) if z0 is not None else None
        rv=[rain.get(t-i*HOUR) for i in range(3)]
        drp=round(sum(rv),5) if None not in rv else None
        tdz=tide.get(t);t0=tide.get(t-10800)
        td=round(tdz-t0,5) if tdz!=None and t0!=None else None
        m=[gate.get(t,(None,)*11) for gate in G]
        r=[t,z,dz,*m[0][:5],*m[1][:5],drp,tdz,td]
        yieldrows.append([r,[x[5:] for x in m]])
    with (TEMP/'aligned.pkl').open('wb') as f:pickle.dump([raw,refs,pairs,yieldrows,dict(issues)],f,protocol=5)

if __name__=='__main__':
    if sys.argv[1]=='east':assemble()
    else:run_gate(int(sys.argv[1]))
