"""从两批同刻观测中抽取逐孔状态码变化区间。运行 python build_cases.py 即可重建。"""
from datetime import datetime, timedelta
from pathlib import Path
import json

OUT = Path(__file__).resolve().parent
SOURCE = OUT.parent / "历史场景整理"
FILES = ("01_同刻工情齐全且两闸流量都有记录.jsonl", "02_同刻工情齐全但流量有缺项.jsonl")
GATES = {"武定门闸": 6, "秦淮新河闸": 12}
HOUR = timedelta(hours=1)
CONTEXT = 3  # 仅用于显示前后背景，不参与变化段判定


def load():
    series = {}
    for filename in FILES:
        with (SOURCE / filename).open(encoding="utf8") as stream:
            for i, line in enumerate(stream, 1):
                doc = json.loads(line)
                t = datetime.fromisoformat(doc["参考时刻"])
                if t in series or t != t.replace(minute=0, second=0, microsecond=0):
                    raise ValueError(f"重复时刻或非整点 {t}")
                if doc["批次"] != filename[:2] or doc["场景ID"] != t.strftime("QHH-%Y%m%d-%H%M%S"):
                    raise ValueError(f"批次或场景 ID 异常 {t}")
                # 后续信息只从与本次相同规则筛选出的独立时刻取得
                doc.pop("一小时后观测", None)
                doc["来源定位"] = {"文件":filename, "JSONL行":i}
                for name, n in GATES.items():
                    snap = doc["逐孔工情"][name]
                    if not snap or snap["lag_seconds"] != 0 or snap["time"] != doc["参考时刻"]:
                        raise ValueError(f"工情不齐或不同刻 {t} {name}")
                    holes = snap["holes"]
                    if set(holes) != set(map(str,range(1,n+1))) or any(v["state"] not in (0,1) for v in holes.values()):
                        raise ValueError(f"孔号或状态码有误 {t} {name}")
                    if sum(v["state"] for v in holes.values()) != snap["status_1_count"]:
                        raise ValueError(f"汇总与逐孔数据不符 {t} {name}")
                series[t] = doc
    return series


def source_key(doc):
    return tuple((f["file"],f.get("sheet")) for g in GATES
                 for _,h in sorted(doc["逐孔工情"][g]["holes"].items())
                 for f in [h["source"]])


def changes(a, b):
    result = {}
    for gate, n in GATES.items():
        before, after = (v["逐孔工情"][gate]["holes"] for v in (a,b))
        diff = {}
        for k in map(str,range(1,n+1)):
            x, y = before[k]["state"], after[k]["state"]
            if x != y:
                diff[k] = [x,y]
        if diff:
            result[gate] = diff
    return result


def split(series):
    runs = []
    for t in sorted(series):
        if t-HOUR not in series or source_key(series[t]) != source_key(series[t-HOUR]):
            runs.append([])
        runs[-1].append(t)
    cases = []
    for run in runs:
        active = []
        for a,b in zip(run, run[1:]):
            diff = changes(series[a],series[b])
            if diff:
                if not active or active[-1][-1][1] != a:
                    active.append([])
                active[-1].append((a,b,diff))
        for group in active:
            start, end = group[0][0], group[-1][1]
            lo = max(run[0], start-CONTEXT*HOUR)
            hi = min(run[-1], end+CONTEXT*HOUR)
            snapshots = []
            for t in run:
                if lo <= t <= hi:
                    role = ("变化前" if t<start else "基准" if t==start else
                            "变化后" if t>end else "变化段末" if t==end else "变化中")
                    snapshots.append({"时段角色":role, **series[t]})
            left, right = (int((start-lo)/HOUR),int((hi-end)/HOUR))
            cases.append({
                "案例ID":start.strftime("QHH-S-%Y%m%d-%H"),"类型":"逐孔状态码变化候选",
                "基准时刻":str(start),"连续变化末时刻":str(end),
                "前置小时":left,"后续小时":right,"前后均完整":left==right==CONTEXT,
                "相邻变化":[{"从":str(a),"至":str(b),"逐孔状态码变化":diff} for a,b,diff in group],
                "时序":snapshots
            })
    return cases,sum(len(run)-1 for run in runs)


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",",":"),allow_nan=False)


def main():
    series=load()
    cases,pairs=split(series)
    stats={"时刻":len(series),"可比时段":pairs,"变化时段":sum(len(c["相邻变化"]) for c in cases),
           "合并后":len(cases),"完整":sum(c["前后均完整"] for c in cases),
           "前置净涨":sum(series[datetime.fromisoformat(c["基准时刻"])]["工况特征"]["东山3小时涨幅"]>0 for c in cases)}
    assert stats["变化时段"]==len({p["从"] for c in cases for p in c["相邻变化"]})
    template=(OUT/"案例浏览模板.html").read_text(encoding="utf8")
    out=template.replace("__DATA__",compact({"stats":stats,"cases":cases}).replace("<",r"\u003c"))
    (OUT/"历史工况案例.html").write_text(out,encoding="utf8")
    (OUT/"历史工况案例.jsonl").write_text("".join(compact(c)+"\n" for c in cases),encoding="utf8")
    print(stats)


if __name__=="__main__":
    main()
