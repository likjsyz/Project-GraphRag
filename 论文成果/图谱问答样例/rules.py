"""2022 年预案条款的人工标注样本，不表示实际调令或执行记录。

start/end 均为 pypdf 抽取后去掉空白的本页字符串中的字符偏移，左闭右开。
条件/动作是本条款的局部提及。两项动作共用一个谓语时，另存各自对象的跨度。
"""
import re
from pathlib import Path

from pypdf import PdfReader


FILE = "data/秦淮河相关数据/02-2022年度江苏省秦淮河超标准洪水防御预案0831.pdf"
VERSION = "2022年度江苏省秦淮河超标洪水防御预案"
SCOPE = "本预案适用于江苏省秦淮河2022年度超标洪水的防御工作。"
OBJECTS = {
    "wuding": "武定门闸", "newriver": "秦淮新河闸",
    "r_station": "秦淮新河站", "r_lock": "秦淮新河船闸",
}
GATES = ("wuding", "newriver")

# 人工划定每个分支的完整原文，条件和动作必须是该分支内唯一可定位的连续片段。
# “必要时”“视情”等保留为限定词，不把它们转换为已经满足的条件。
RULES = [
    (
        "r_flood", "洪水期排洪 · 警戒水位", "（2）洪水期排洪 · 第一分支",
        "当东山水位超过警戒水位（8.8m），武定门闸和秦淮新河闸视情开闸排水，"
        "武定门闸优先开启，控制东山水位不超过警戒水位",
        [("东山水位超过警戒水位（8.8m）", "水位", ">")],
        [(GATES, "视情", "开闸排水")],
    ),
    (
        "r_rising", "洪水期排洪 · 水位趋势与降雨预报", "（2）洪水期排洪 · 第二分支",
        "当东山水位继续上涨，且天气预报有暴雨或更大量级降雨时，武定门闸、秦淮新河闸应全力排洪，"
        "秦淮新河站视情开机抽排，必要时可开启秦淮新河船闸协助排洪。",
        [("东山水位继续上涨", "水位趋势", "继续上涨"),
         ("天气预报有暴雨或更大量级降雨", "预报降雨量级", "暴雨或更大")],
        [(GATES, "应", "全力排洪"), (("r_station",), "视情", "开机抽排"),
         (("r_lock",), "必要时可", "开启秦淮新河船闸协助排洪")],
    ),
    (
        "r_pre", "水位预降 · 降雨预报", "（1）水位预降 · 第一分支",
        "当天气预报有较大降雨时，武定门闸、秦淮新河闸应适时开闸，充分利用长江潮位涨落规律抢排，"
        "预降东山水位到6.5m~6.8m左右",
        [("天气预报有较大降雨", "预报降雨量级", "较大")],
        [(GATES, "应适时", "开闸，充分利用长江潮位涨落规律抢排")],
    ),
    (
        "r_pump", "水位预降 · 自排受阻", "（1）水位预降 · 第二分支",
        "当长江潮位较高，两闸自排受阻，必要时利用秦淮新河站抽排。",
        [("长江潮位较高", "长江潮位", "较高"), ("两闸自排受阻", "两闸自排", "受阻")],
        [(("r_station",), "必要时", "利用秦淮新河站抽排")],
    ),
    (
        "r_back", "防止江水倒灌", "（3）防止江水倒灌",
        "当长江潮位高于内河水位，且内河无引水要求时，武定门闸、秦淮新河闸应及时关闸，防止江水倒灌。",
        [("长江潮位高于内河水位", "长江潮位与内河水位", ">"), ("内河无引水要求", "引水要求", "无")],
        [(GATES, "应及时", "关闸")],
    ),
]


def _span(context, text, offset=0):
    if context.count(text) != 1:
        raise ValueError(f"预案标注缺失或重复，需复核原文与版本：{text}")
    start = offset + context.index(text)
    return {"start": start, "end": start + len(text)}


def build_rules(project: Path, node, edge):
    reader = PdfReader(project / FILE)
    cover, page = (re.sub(r"\s+", "", reader.pages[i].extract_text() or "") for i in (0, 5))
    _span(cover, VERSION)
    _span(page, "（一）常规调度1、入江枢纽工程调度")
    node("r_scope", "来源", VERSION, path=FILE, page=1, locator="PDF 第1页 · （三）适用范围",
         excerpt=SCOPE, **_span(cover, SCOPE))
    for obj in ("r_station", "r_lock"):
        node(obj, "工程原文提及", OBJECTS[obj], note="按原文保留，未合并为节制闸")
    for rid, title, section, excerpt, conditions, actions in RULES:
        span = _span(page, excerpt)
        loc = dict(path=FILE, page=6, locator="PDF 第6页 · 入江枢纽工程调度 · " + section)
        node(rid, "调度规则", title, version=VERSION, year=2022, scope=SCOPE, logic="AND",
             annotation="人工标注，原文定位校验", excerpt=excerpt, **loc, **span)
        node(rid + "_src", "来源", VERSION, excerpt=excerpt, **loc, **span)
        edge(rid, "规则原文来源", rid + "_src")
        edge(rid, "适用范围来源", "r_scope")
        for i, (text, metric, op) in enumerate(conditions):
            cid = f"{rid}_c{i}"
            extra = {}
            if rid == "r_flood":
                cid = "r_threshold"
                threshold = re.search(r"超过警戒水位（([0-9.]+)m）", text)
                if not threshold or op != ">":
                    raise ValueError("请复核警戒水位比较符、数值和单位")
                extra["threshold_m"] = float(threshold.group(1))
            node(cid, "规则条件", text, metric=metric, operator=op, text=text,
                 **extra, **loc, **_span(excerpt, text, span["start"]))
            edge(rid, "包含触发条件", cid)
            if text.startswith("东山水位"):
                edge(cid, "监测对象", "east")
        for targets, qualifier, action in actions:
            text = qualifier + action
            for obj in targets:
                aid = rid + "_" + obj
                name = OBJECTS[obj]
                obj_span = _span(excerpt.split("，武定门闸优先开启")[0], name, span["start"])
                node(aid, "规则动作", name + " · " + text, action=action, qualifier=qualifier,
                     text=text, **loc, **_span(excerpt, text, span["start"]))
                edge(rid, "规定动作", aid)
                edge(aid, "作用对象", obj, text=name, **obj_span)
        if rid == "r_flood":
            text = "武定门闸优先开启"
            edge("r_flood_wuding", "规则要求优先于", "r_flood_newriver",
                 text=text, **_span(excerpt, text, span["start"]))
