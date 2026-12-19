"""生成静态属性图、按时刻定位的事实索引和可离线使用的查询页。"""
from collections import Counter
import csv
import html
import json
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
import re

from events import build_events
from rules import build_rules

OUT = Path(__file__).resolve().parent
PROJECT = OUT.parents[1]
HIST = OUT.parent / "历史场景整理"
STATIONS = PROJECT / "data/秦淮河相关数据/站点+水雨情"
GATES = ("武定门闸", "秦淮新河闸")
BATCH = ["01_同刻工情齐全且两闸流量都有记录", "02_同刻工情齐全但流量有缺项",
         "03_工情在参考时刻前5分钟内", "04_水情特征齐全但两闸工情未配齐"]
FIELDS = ["东山水位", "东山3小时涨幅", "武定门闸上", "武定门闸下", "秦淮新河闸上", "秦淮新河闸下"]


def rel(path):
    return path.relative_to(PROJECT).as_posix()


def build_graph():
    nodes, edges = {}, []

    def node(id, kind, label, **props):
        if id in nodes:
            raise ValueError(f"重复节点 {id}")
        nodes[id] = dict(id=id, type=kind, label=label, properties=props)

    def edge(source, predicate, target, **props):
        edges.append(dict(source=source, predicate=predicate, target=target, properties=props))

    stations = STATIONS / "站点.csv"
    node("stations", "来源", stations.name, path=rel(stations))
    with stations.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            code = row["STCD"].strip()
            key = "east" if code == "62702350" else "s_" + code
            name = row["STNM"].strip()
            node(key, "站点", "东山站" if key == "east" else name, code=code,
                 source_name=name, river=row["RVNM"].strip(), datum=row["DTMNM"].strip(),
                 station_type=row["STTP"].strip(), line=reader.line_num, path=rel(stations))
            edge(key, "站点资料来源", "stations", line=reader.line_num)

    # 区分工程与同名测站。仅沿用 build_scenes.py 采用的站码。
    for key, label, code, aliases in [
            ("wuding", "武定门节制闸", "62702451", ["武定门闸", "武闸"]),
            ("newriver", "秦淮新河节制闸", "62702400", ["秦淮新河闸", "新河闸", "新闸"])]:
        if nodes["s_" + code]["label"] != aliases[0]:
            raise ValueError(f"站码与工程名称待复核 {code}")
        node(key, "工程", label, aliases=aliases)
        edge(key, "样例采用测站", "s_" + code, basis="历史场景整理/build_scenes.py · STATION_CODES")

    for key, name, date, phrase in [
            ("wuding", "武定门节制闸", "2019-02-19", "于1960年9月建成"),
            ("newriver", "秦淮新河水利枢纽", "2019-04-28", "节制闸设12孔平板直升门，设计排洪流量800立方米每秒")]:
        path = PROJECT / "data/补充资料/工程资料" / (name + "_管理处工程简介.html")
        raw = html.unescape(re.sub("<[^>]+>", "", path.read_text(encoding="utf-8")))
        normalized = re.sub(r"\s+", "", raw)
        idx = normalized.index(phrase)
        if date not in normalized:
            raise ValueError("工程资料版本需复核")
        doc = "info_" + key
        node(doc, "来源", name + "工程简介", path=rel(path), date=date, excerpt=phrase,
             start=idx, end=idx+len(phrase), locator="网页去标签、解码实体、去空白后字符区间")
        edge(key, "工程资料来源", doc)
        if key == "newriver":
            node("hub", "枢纽", "秦淮新河水利枢纽")
            edge("hub", "组成工程", key, evidence=doc)
            m = re.search(r"设(\d+)孔.*?设计排洪流量(\d+)立方米每秒", phrase)
            node("design", "工程属性", "节制闸设计参数", holes=int(m[1]),
                 design_flow_m3s=int(m[2]), as_of=date)
            edge(key, "具有属性", "design")
            edge("design", "依据", doc)

    build_rules(PROJECT, node, edge)
    build_events(PROJECT, node, edge)
    # 两个时刻包围会商记录，只表达时间邻近关系。为抽查提供场景样本。
    for t in ["2023071705", "2023071706"]:
        node("h_"+t, "历史场景索引", datetime.strptime(t,"%Y%m%d%H").strftime("%Y-%m-%d %H:00"), key=int(t))
    for n in nodes.values():
        if n["type"] == "会商记录" and n["properties"]["time"].startswith("2023-07-17 05:"):
            edge(n["id"], "同小时前一整点", "h_2023071705")
            edge(n["id"], "后一整点", "h_2023071706")
    for e in edges:
        if e["source"] not in nodes or e["target"] not in nodes:
            raise ValueError(f"没有相应节点 {e}")
    return dict(nodes=list(nodes.values()), edges=edges)


def local_observations(name, code, field):
    """只取指定测站整点的同期原始数值。异值重复标冲突，缺测不插值。"""
    path = STATIONS / (name + ".csv")
    seen = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for r in reader:
            if r["STCD"] != code or not r[field]:
                continue
            t = datetime.fromisoformat(r["TM"].replace("/", "-"))
            if t.minute or t.second or t.microsecond:
                continue
            when = int(t.strftime("%Y%m%d%H"))
            v = float(r[field])
            if not isfinite(v):
                continue
            value = [v,reader.line_num,r.get("INTV")]
            if when in seen and seen[when][::2] != value[::2]:
                seen[when] = [None, reader.line_num, "冲突"]
            else:
                seen.setdefault(when, value)
    return seen


def make_index():
    rows, paths, counts = {}, {}, Counter()
    rain = local_observations("雨情", "62702350", "DRP")
    tide = local_observations("潮位水情", "60116200", "TDZ")
    def ref(x):
        if not x:
            return None
        key = x["file"] + (" · " + x["sheet"] if x.get("sheet") else "")
        return [paths.setdefault(key, len(paths)), x["line"]]

    def snapshot(snap, gate, time):
        if snap is None:
            return None
        lag = snap["lag_seconds"]
        if not 0 <= lag <= 300 or datetime.fromisoformat(snap["time"]) + timedelta(seconds=lag) != time:
            raise ValueError(f"时间未对齐 {time} {gate}")
        values = []
        for i in range(1, (6 if gate == GATES[0] else 12)+1):
            hole = snap["holes"][str(i)]
            values.append([hole["state"],hole["height_raw"],*ref(hole["source"])])
        return [lag, int(snap["meaning_verified"]), values]

    stats = json.loads((HIST / "整理统计.json").read_text(encoding="utf-8"))
    isolated = json.loads((HIST / "待核水位.json").read_text(encoding="utf-8"))
    for batch, stem in enumerate(BATCH, 1):
        with (HIST / (stem+".jsonl")).open(encoding="utf-8") as stream:
            for line, raw in enumerate(stream, 1):
                d = json.loads(raw)
                time = datetime.fromisoformat(d["参考时刻"])
                key = int(time.strftime("%Y%m%d%H"))
                if (time.minute or time.second or time.microsecond or key in rows
                    or d["场景ID"] != time.strftime("QHH-%Y%m%d-%H%M%S") or int(d["批次"]) != batch):
                    raise ValueError(f"重复或异常时间 {stem} {line}")
                obs = [d["工况特征"][k] for k in FIELDS]
                if not all(map(isfinite, obs)) or obs[5] == 88.88:
                    raise ValueError(f"水位待核 {key}")
                refs = [ref(d["水情来源"][k]) for k in ("东山","东山前三小时",*GATES)]
                flow = [d["总过闸流量原值"][g] for g in GATES]
                snaps = [snapshot(d["逐孔工情"][g],g,time) for g in GATES]
                expected = (4 if None in snaps else 3 if any(s[0] for s in snaps)
                            else 2 if any(q["value"] is None for q in flow) else 1)
                if expected != batch:
                    raise ValueError(f"场景分批不符 {key}")
                # 不读“一小时后观测”作为检索特征，不混入流量估算补充。
                rows[key] = [key,batch,line,*obs,*[q["value"] for q in flow],*snaps,
                             refs,[ref(q.get("source")) for q in flow],
                             rain.get(key),tide.get(key),[q.get("quality") for q in flow]]
                counts[batch] += 1
        if counts[batch] != stats["分批统计"][f"{batch:02}"]["样本"]:
            raise ValueError(f"统计不符 {stem}")
    if any(int(datetime.fromisoformat(o["参考时刻"]).strftime("%Y%m%d%H")) in rows for o in isolated):
        raise ValueError("待核时刻误入")
    return {"rows":[rows[k] for k in sorted(rows)], "paths":list(paths), "batches":BATCH, "isolated":isolated}


def main():
    graph = build_graph()
    index = make_index()
    for n in graph["nodes"]:
        if n["type"]=="历史场景索引" and not any(r[0]==n["properties"]["key"] for r in index["rows"]):
            raise ValueError(n)
    template = (OUT / "viewer.template.html").read_text(encoding="utf-8")
    script = (OUT / "retrieve.js").read_text(encoding="utf-8")
    data = json.dumps({"graph":graph,**index}, ensure_ascii=False, allow_nan=False, separators=(",",":"))
    page = template.replace("__APP_JS__",script).replace("__GRAPH_DATA__",data.replace("<",r"\u003c"))
    (OUT / "知识图谱.json").write_text(json.dumps(graph,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT / "秦淮河图谱问答.html").write_text(page,encoding="utf-8")
    print(f'{len(graph["nodes"])} 个静态节点，{len(graph["edges"])} 条关系，{len(index["rows"])} 个时刻')
    print(Counter(n["type"] for n in graph["nodes"]))


if __name__ == "__main__":
    main()
