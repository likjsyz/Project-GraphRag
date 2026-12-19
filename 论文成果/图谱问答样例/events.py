"""从四份 2023 年调度过程图读取证据，在第二阶段标注一段可追溯的会商过程。

text_index 是 SVG 文档顺序中从 1 开始的 text 序号（计入空项和标题）。
excerpt 保留节点子树的完整文字，只把连续空白压成空格。候选不推断时间，
也不自动把对话中的孔数、开度、建议升级为操作事实。
"""

from hashlib import sha256
from pathlib import Path
import re
from xml.etree import ElementTree as ET


# 本例只处理已逐项查阅的文本版本。增补或替换过程图后，须先复核隐私与编号。
_VERSIONS = {
    "20230617": "9f176dd9aab4206f41e1f7415f14833cf3e8313de631d83079c92fb2c14392e4",
    "20230715": "4a56ac976ff24bb2efc1c4cc7ca068d47564b12c465a571d071b7b6bd2725103",
    "20230718": "4f30de65a30b1267f10d36272fa7ff92e6cbd4c448576b57763dd165739bfa84",
    "20230822": "b0ccdde20319d16f62778d81319098174ef4a5f9bd93a8154e7299c607b5904c",
}

# 键为第二阶段的 text 序号。仅对明确的会商对象或上下文清楚的简称做工程关联。
_BOTH = ("wuding", "newriver")
_MESSAGES = {
    8: ("询问", "询问两闸流量是否已加大", _BOTH),
    9: ("反馈", "管理处称已安排，尚未给出结果", ()),
    10: ("进度反馈", "管理处报告两闸正在调整", _BOTH),
    11: ("雨情反馈", "管理处提示降雨仍在持续", ()),
    12: ("条件要求", "防指中心提出稳定后继续加大", ()),
    13: ("确认收到", "管理处确认收到消息", ()),
    14: ("雨情反馈", "防指中心描述近两小时南京降雨及移动趋势", ()),
    15: ("涨势描述", "报告涨速，未在本条中明确站点", ()),
    16: ("通知", "管理处转述已通知两闸进一步调整", _BOTH),
    17: ("报送要求", "要求调整完毕后反馈流量及水位", ()),
    18: ("建议", "防指中心转述南京对两闸尽早全开的建议", _BOTH),
    20: ("反馈", "管理处就全开与孔流的比较反馈下游水位情况", ()),
    29: ("条件意向", "管理处描述待水势稳定后视水位变化再作调整的意向", ()),
    33: ("调整情况报告", "管理处报告秦淮新河节制闸调整及即时水情", ("newriver",)),
    34: ("调整情况报告", "管理处报告武定门节制闸调整及即时水情", ("wuding",)),
}

_KEYWORDS = {
    "武定门闸": r"武定门(?:节制闸|闸|[和0-9])|武闸",
    "秦淮新河闸": r"新河(?:节制闸|闸|流量|[0-9])|新闸",
    "东山站": "东山",
    "赤山闸": "赤山闸",
    "泵站": "泵站|开机|停机",
    "降雨": "降雨|暴雨|雨量|下雨|强天气|雨情",
    "水位": "水位",
    "流量": "流量",
    "调度": "调度|调整|通知|两闸|开闸|关闸",
}


def _message(index, excerpt):
    """time 是图中消息时间，action_time 是消息追述的调整时间，精度单独记录。"""
    category, summary, gates = _MESSAGES[index]
    stamp = re.search(r"2023-07-17 05:\d\d(?::\d\d)?$", excerpt).group()
    props = dict(
        time=stamp if len(stamp) == 19 else stamp + ":00",
        time_precision="秒" if len(stamp) == 19 else "分钟",
        category=category,
        speaker=excerpt.split("：", 1)[0],
        summary=summary,
        review="人工样例，仅表明过程图中的表述，不能替代正式指令或执行日志。",
    )
    if index in (33, 34):
        # 仅解析已经核对过的两段回报，缺失单位的会商描述不作数字推断。
        match = re.search(
            r"(5:\d\d)调整为(\d+)孔([\d.]+)米，上游水位([\d.]+)米，"
            r"下游水位([\d.]+)米，流量([\d.]+)立方米每秒", excerpt
        )
        at, holes, opening, upstream, downstream, flow = match.groups()
        props.update(action_time="2023-07-17 0" + at, holes=int(holes),
                     opening_m=float(opening), upstream_m=float(upstream),
                     downstream_m=float(downstream), flow_m3s=float(flow))
    return props, gates


def build_events(project: Path, node, edge):
    """按文件和原文序号稳定建图。相同文字在同图内保留一份并记录所有位置。"""
    folder = project / "data" / "秦淮河相关数据" / "2-2023年调度过程"
    previous = None
    for phase, (prefix, expected) in enumerate(_VERSIONS.items(), 1):
        path, = folder.glob(prefix + "-*.svg")
        relative = path.relative_to(project).as_posix()
        parts = [" ".join("".join(t.itertext()).split())
                 for t in ET.parse(path).iter("{http://www.w3.org/2000/svg}text")]
        if sha256("\n".join(parts).encode()).hexdigest() != expected:
            raise ValueError(f"{relative} 文字发生变化，请先复核片段编号、隐私和标注")

        doc_id = f"evt_doc_{phase}"
        node(doc_id, "调度过程图", path.name, path=relative, phase=phase)
        positions = {}
        for i, text in enumerate(parts, 1):
            # 排除标题、单独的时距标签、人员提及及难以判明是否含个人署名的片段。
            if (len(text) <= 6 or text.startswith("秦淮河流域 调度过程")
                    or re.search(r"[@＠]|方[：:]|方[点面]雨量", text)
                    or re.fullmatch(r"(?:降雨开始|开机)约?\d+小时(?:\d+分)?后", text)):
                continue
            positions.setdefault(text, []).append(i)
        for excerpt, indices in positions.items():
            i = indices[0]
            uid = f"evt_{phase}_{i:03}"
            keywords = [k for k, pattern in _KEYWORDS.items() if re.search(pattern, excerpt)]
            loc = "第 " + "、".join(map(str, indices)) + " 个 text 元素"
            props = dict(path=relative, locator=loc, phase=phase, text_index=i, excerpt=excerpt)
            if phase == 2 and i in _MESSAGES:
                data, gates = _message(i, excerpt)
                props.update(data, keywords=keywords + [data["category"], data["speaker"]])
                node(uid, "会商记录", data["summary"], **props)
                for gate in gates:
                    edge(uid, "涉及工程", gate)
                if previous:
                    edge(previous, "下一条会商记录", uid, scope="仅限所选样例，按消息时间和原文顺序")
                previous = uid
            elif keywords:
                review = "未标注候选，日期和指代待核，不能直接作为调度事实。"
                if phase == 4 and "2023-08-13" in excerpt:
                    review = "图内标注 8 月 13 日，与相邻的 8 月 22 日记录不同，不能合并。"
                elif (phase, i) in {(2, 51), (3, 7)}:
                    review = "原文分钟字段不完整，未推定具体时刻。"
                node(uid, "调度片段", f"阶段 {phase} · 片段 {i}", **props,
                     keywords=keywords, review=review)
            else:
                continue
            edge(uid, "摘自", doc_id, locator=loc)

    edge("evt_2_018", "后续反馈", "evt_2_020")
    for report in ("evt_2_033", "evt_2_034"):
        edge("evt_2_016", "后续相关报告", report, scope="同次会商中参数相符，未证明指令执行关系")
