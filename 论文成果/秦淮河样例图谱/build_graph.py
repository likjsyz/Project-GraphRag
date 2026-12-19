"""Build the Qinhuai River sample graph from the project's source files."""

import csv
import json
import re
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader


OUTPUT = Path(__file__).resolve().parent
PROJECT = OUTPUT.parents[1]
DATA = PROJECT / "data" / "秦淮河相关数据"
STATIONS = DATA / "站点+水雨情" / "站点.csv"
PLAN = DATA / "02-2022年度江苏省秦淮河超标准洪水防御预案0831.pdf"
OBSERVED_AT = "2020-06-17 08:00:00"
RULE_TEXT = (
    "当东山水位超过警戒水位（8.8m），武定门闸和秦淮新河闸视情开闸排水，"
    "武定门闸优先开启，控制东山水位不超过警戒水位"
)


def select_rows(path, station_codes, observed_at=None):
    matches = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            station_code = row["STCD"]
            if station_code not in station_codes:
                continue
            if observed_at and row["TM"].replace("/", "-") != observed_at:
                continue
            if station_code in matches:
                raise ValueError(f"Duplicate matching rows: {path.name}, {station_code}")
            matches[station_code] = (reader.line_num, row)
    if matches.keys() != set(station_codes):
        raise ValueError(f"Missing matching rows: {path.name}, {set(station_codes) - matches.keys()}")
    return matches


def build_graph():
    graph = {"title": "秦淮河调度知识图谱样例", "nodes": [], "edges": []}

    def node(id_, kind, label, **properties):
        graph["nodes"].append({"id": id_, "type": kind, "label": label, "properties": properties})

    def edge(source, predicate, target, **properties):
        graph["edges"].append({"source": source, "predicate": predicate, "target": target, "properties": properties})

    def source(id_, path, locator, **properties):
        node(id_, "来源", path.name, path=path.relative_to(PROJECT).as_posix(), locator=locator, **properties)

    page = PdfReader(PLAN).pages[5].extract_text() or ""
    compact_page = re.sub(r"\s+", "", page)
    if RULE_TEXT not in compact_page or "（2）、洪水期排洪" not in compact_page:
        raise ValueError("The expected flood discharge clause was not found in PDF page 6.")
    source("src_plan", PLAN, "PDF 第6页 · （一）常规调度 · 1. 入江枢纽工程调度 · （2）洪水期排洪", excerpt=RULE_TEXT)
    source("src_stations", STATIONS, "按站点编码 STCD 定位，各站点的原始行号见对应来源关系。")

    objects = {"east": "62702350", "wuding": "62702451", "newriver": "62702400"}
    stations = select_rows(STATIONS, objects.values())
    for object_id, code in objects.items():
        line, row = stations[code]
        label = "东山站" if object_id == "east" else row["STNM"].strip()
        node(object_id, "工程与站点", label, station_code=code, source_name=row["STNM"].strip(),
             river=row["RVNM"].strip(), datum=row["DTMNM"].strip())
        edge(object_id, "站点资料来源", "src_stations", line=line, station_code=code)

    node("rule", "调度规则", "洪水期排洪规则", scope="洪水期", version="2022 年度防御预案",
         excerpt=RULE_TEXT, objective="控制东山水位不超过警戒水位",
         scope_limit="样例仅入图本款第一分支。")
    edge("rule", "规则原文来源", "src_plan")
    node("condition", "规则条件", "东山水位 > 8.8 m", metric="水位", operator=">", threshold_m=8.8)
    edge("rule", "包含触发条件", "condition")
    edge("condition", "监测对象", "east")

    for gate, action_id, label in [("wuding", "act_wuding", "武定门闸视情排水"),
                                   ("newriver", "act_newriver", "秦淮新河闸视情排水")]:
        node(action_id, "规则动作", label, action="开闸排水", qualifier="视情",
             meaning="条款规定的动作，实际执行需另有证据。")
        edge("rule", "规定动作", action_id)
        edge(action_id, "作用对象", gate)
    edge("act_wuding", "规则要求优先于", "act_newriver")

    evidence = [
        ("east", "obs_east", DATA / "站点+水雨情" / "河道水情.csv", {"Z": "level_m"}),
        ("wuding", "obs_wuding", DATA / "武定门闸历史水情.csv", {"UPZ": "upstream_m", "DWZ": "downstream_m"}),
        ("newriver", "obs_newriver", DATA / "秦淮新河闸历史水情.csv", {"UPZ": "upstream_m", "DWZ": "downstream_m"}),
    ]
    east_level = None
    for object_id, record_id, path, columns in evidence:
        code = objects[object_id]
        line, record = select_rows(path, [code], OBSERVED_AT)[code]
        values = {field: float(Decimal(record[raw])) for raw, field in columns.items()}
        if object_id == "east":
            east_level = Decimal(record["Z"])
            label = f"东山站实测 {east_level:.2f} m"
        else:
            station = stations[code][1]["STNM"].strip()
            label = f"{station}闸上／闸下水位"
        node(record_id, "监测记录", label, station_code=code, observed_at=OBSERVED_AT, **values)
        edge(record_id, "监测对象", object_id)
        source(f"src_{record_id}", path, f"CSV 第{line}行 · STCD={code} · TM={record['TM']}",
               raw_fields={key: record[key] for key in ("STCD", "TM", *columns)})
        edge(record_id, "监测数据来源", f"src_{record_id}")

    condition_met = east_level > Decimal("8.8")
    node("replay", "回放核验", "历史水位阈值回放", observed_at=OBSERVED_AT,
         comparison=f"{east_level:.2f} m > 8.8 m", threshold_met=condition_met,
         conclusion="该样本超过阈值。" if condition_met else "该样本未超过阈值。",
         unverified="2020年实际适用规程、当时调度工况、两闸启闭及先后顺序。",
         comparison_scope="使用2022年度预案阈值对2020年实测值作离线回放。")
    edge("replay", "检验条件", "condition")
    edge("replay", "采用实测证据", "obs_east")
    edge("replay", "同时间水情参考", "obs_wuding")
    edge("replay", "同时间水情参考", "obs_newriver")

    ids = {item["id"] for item in graph["nodes"]}
    if len(ids) != len(graph["nodes"]) or any(
        item["source"] not in ids or item["target"] not in ids for item in graph["edges"]
    ):
        raise ValueError("Graph contains duplicate nodes or unresolved edges.")
    return graph


def main():
    graph = build_graph()
    data = json.dumps(graph, ensure_ascii=False, indent=2)
    (OUTPUT / "graph.json").write_text(data + "\n", encoding="utf-8")
    template = (OUTPUT / "viewer.template.html").read_text(encoding="utf-8")
    (OUTPUT / "秦淮河样例图谱.html").write_text(
        template.replace("__GRAPH_DATA__", data.replace("<", "\\u003c")), encoding="utf-8"
    )
    print(f"Built {len(graph['nodes'])} nodes and {len(graph['edges'])} edges.")


if __name__ == "__main__":
    main()
