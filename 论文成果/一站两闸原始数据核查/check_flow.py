"""Use all source observations for water-level-only baseline and audit the zero-state subset."""
from assess import *

def main():
    R=json.loads((OUT/"核查指标.json").read_text(encoding='utf8'))
    R['more']=[]
    for j in range(2):
        k=str(j)
        S,_,_=combine(['b'+k,'hist'+k,'weir'+k],3,2)
        A=np.asarray([[t,u,d,u-d,q] for t,(u,d,q) in S.items() if None not in (u,d,q)])
        # Freeze all test observations in each ISO week, no same-week or adjacent three-day training.
        days=A[:,0].astype('int64')//86400
        weeks=(days+3)//7
        errors=[];review=[];same=set()
        for g,vals in refs[j].items():
            same.update(v[0] for v in vals if v[1]==0)
        for w in np.unique(weeks):
            sel=np.nonzero(weeks==w)[0]
            loc=np.nonzero(weeks!=w)[0]
            X=A[:,1:4]
            # 相对于整周额外留出前后各 3 个自然日，避免同次过程渗入
            loc=loc[(days[loc]<w*7-3-3)|(days[loc]>w*7-3+6+3)]
            if len(set(days[loc]))<5:continue
            std=np.std(X[loc],axis=0)
            for i in sel:
                dist=(((X[loc]-X[i])/std)**2).sum(axis=1)
                best={}
                for p in loc[np.argsort(dist,kind='stable')]:
                    best.setdefault(days[p],p)
                    if len(best)==5:break
                ev=[A[i,0],A[i,-1],float(np.median(A[list(best.values()),-1]))]
                errors.append(ev)
                if A[i,0] in same:review.append(ev)
        extra={'全时段水位近邻':stats(errors),'同刻子集水位近邻':stats(review)}
        for lag in [0,300]:
            values=[v for v0 in refs[j].values() for v in v0 if v[1]<=lag and v[4]==0]
            missing=[(r,m) for r,m in rows if ready(r,core) and all(u[0]<=lag for u in m) and r[7+5*j]==None]
            extra[str(lag)]={
              '码1孔数为0且有总流量':len(values),'其中总流量为0':sum(v[6]==0 for v in values),
              '日期':len({v[0]//86400 for v in values}),'年份':sorted(set(date(v[0])[:4] for v in values)),
              '核心缺口':len(missing),'其中码1孔数为0':sum(v[6+5*j]==0 for v,m in missing),
              '其中有工情流量':sum(m[j][2]!=None for v,m in missing),
              '其中全孔码0且工情流量为0':sum(v[6+5*j]==0 and m[j][2]==0 for v,m in missing)}
        print(GATES[j],extra,flush=True)
        R['more'].append(extra)
    (OUT/'核查指标.json').write_text(json.dumps(R,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()
