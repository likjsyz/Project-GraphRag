"""一站两闸历史调度案例库。Python 3.10+，仅需 openpyxl 读取 Excel。

在脚本所在目录执行 python build_cases.py --baseline 即可重建本批次三张表。
python build_cases.py --check-only 只检查输入和复算逻辑，不会替换文件。
可用 --source、--metadata、--out 指定输入和输出。--baseline 仅用于当前批次回归检查。
只写三张 CSV（UTF-8 BOM）。所有时间沿用原表本地时间，区间含首尾，空值表示不适用或不可用。

工况表为源记录，关联表主键为 (case_id, condition_id)，按时序编号还原过程。
案例表以参考工况ID关联工况表，初始特征同时给出便于检索的副本。
调整案例以第一次变化前一小时为参考，最后一次变化为观察基准。
维持案例取片段第4个整点为参考，下一小时为观察基准。维持仅表示开孔数不变。
1/3/6 小时变化均用后值减观察基准值。6 小时为扩展读数，不扩大案例边界。
只有同段且后6小时内无新增调整才报告6小时变化。1/3小时有后续调整时保留并标注。
前期其他调整指参考前3小时的三个变化区间，不包括起点前至起点的变化。
检索只用参考时刻及之前的水位、可复算涨幅、开孔数和水位差。估算流量可能使用后续资料。
分段、类别、调度行为、后续演变及质量标签供回溯，不能用作实时预测输入。
"""
import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
ROOT = next((p for p in HERE.parents if (p / "data").is_dir()), Path.cwd())
SOURCE = ROOT / "data/东山水位与两闸工况_完整版_含估算.xlsx"
META = ROOT / "outputs/01a27328-4243-7802-a31c-55d6d76795ef/一站两闸_工况与流量来源_全量估算版.jsonl"
FILES = ("历史工况表.csv", "历史调度案例表.csv", "案例工况关联表.csv")
HOUR = timedelta(hours=1)
TURN = 5  # 厘米。水情反转及维持过程分段的探索性阈值
RAPID = 10  # 厘米/3小时
GATES = ("武定门闸", "秦淮新河闸")
HEAD = ("工况时间", "东山水位 (m)", "3小时涨幅 (m)", "武定门闸上 (m)", "武定门闸下 (m)",
        "武定门水位差 (m)", "武定门开孔数", "武定门总过闸流量 (m³/s)", "新河闸上 (m)",
        "新河闸下 (m)", "新河水位差 (m)", "新河开孔数", "新河总过闸流量 (m³/s)")
KEYS = ("时间", "东山水位", "东山3小时涨幅", "武定门闸上水位", "武定门闸下水位",
        "武定门水位差", "武定门开孔数", "武定门总过闸流量", "秦淮新河闸上水位",
        "秦淮新河闸下水位", "秦淮新河水位差", "秦淮新河开孔数", "秦淮新河总过闸流量")
SOURCE_TYPES = {"原值": "原值", "规则补零": "规则补零", "开闸估算": "估算", "本次估算": "估算"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def yn(value):
    return "是" if value else "否"


def cm(number):
    return round(number * 100)


def delta(start, end):
    return round(end - start, 2)


def change_label(dw, dn):
    if dw * dn < 0:
        return "一增一减"
    return "增开" if dw + dn > 0 else "减开" if dw + dn < 0 else "维持"


def gate_label(dw, dn):
    if dw and dn:
        return "两闸"
    return GATES[0] if dw else GATES[1] if dn else "无"


@dataclass
class Hour:
    t: datetime
    row: tuple
    segment: int
    pos: int
    dw: int
    dn: int
    provenance: dict

    @property
    def key(self):
        return self.t.strftime("C%Y%m%d%H%M")

    @property
    def sid(self):
        return f"S{self.segment:03d}"

    @property
    def event(self):
        return self.t.strftime("E%Y%m%d%H%M") if self.dw or self.dn else ""


def source_fields(row, meta):
    fields = {}
    for gate, col in zip(GATES, (7, 12)):
        info = meta["流量来源"][gate]
        kind = SOURCE_TYPES[info["类型"]]
        q, holes = row[col], row[col - 1]
        original = info["原总过闸流量"]
        changed = not math.isclose(q, meta[KEYS[col]], abs_tol=1e-8)
        if kind == "原值":
            valid = original is not None and math.isclose(q, original, abs_tol=1e-8) and not changed
        elif kind == "规则补零":
            valid = original is None and holes == 0 and q == 0 and not changed
        else:
            valid = original is None and holes > 0
        check(valid, f"{row[0]} {gate}流量与来源记录不一致")
        warnings = []
        if q < 0:
            warnings.append("负流量，流向待核")
        if (holes == 0) != (q == 0):
            warnings.append("开孔数与流量零值不一致")
        fields[gate + "流量来源"] = kind
        fields[gate + "原来源标签"] = info["类型"]
        fields[gate + "估值较来源记录更新"] = yn(changed)
        fields[gate + "流量提示"] = "；".join(warnings)
    return fields


def read_hours(source, metadata):
    lookup = {}
    with metadata.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            m = json.loads(line)
            time = datetime.fromisoformat(m["时间"])
            check(time not in lookup, f"来源时间重复 {time}")
            lookup[time] = m
    data, segments = [], []
    book = load_workbook(source, read_only=True, data_only=True)
    try:
        rows = book["工况明细"].values
        check(tuple(next(rows)) == HEAD, "工况明细列名或顺序不符")
        for line, row in enumerate(rows, 2):
            t = row[0]
            check(isinstance(t, datetime) and not (t.minute or t.second or t.microsecond),
                  f"第{line}行时间不是整点")
            check(not data or t > data[-1].t, f"第{line}行时间未递增")
            check(t in lookup, f"缺少 {t} 的流量来源")
            m = lookup.pop(t)
            for col, value in enumerate(row[1:], 1):
                check(isinstance(value, (float, int)) and math.isfinite(value)
                      and abs(value - round(value, 2)) < 1e-8, f"第{line}行 {HEAD[col]} 无效或超出精度")
                if col not in (7, 12):
                    check(math.isclose(value, m[KEYS[col]], abs_tol=1e-8),
                          f"第{line}行 {HEAD[col]} 与来源记录不符")
            for col, capacity in [(6, 6), (11, 12)]:
                check(row[col] == int(row[col]) and 0 <= row[col] <= capacity, f"第{line}行开孔异常")
                check(cm(row[col-3])-cm(row[col-2]) == cm(row[col-1]), f"第{line}行水位差异常")
            if not data or t - data[-1].t != HOUR:
                segments.append([])
            pos = len(segments[-1])
            dw, dn = (int(row[c] - data[-1].row[c]) if pos else 0 for c in (6, 11))
            if pos >= 3:
                check(cm(row[1])-cm(data[-3].row[1]) == cm(row[2]), f"第{line}行涨幅异常")
            segments[-1].append(len(data))
            data.append(Hour(t, row, len(segments), pos, dw, dn, source_fields(row, m)))
    finally:
        book.close()
    check(data and not lookup, "来源与工况表的时间集合不同或工况表为空")
    return data, segments


@dataclass
class Case:
    left: int
    right: int
    events: tuple = ()
    special: str = ""
    reversal: str = ""
    mixed: bool = False

    @property
    def ref(self):
        return self.left + 3

    @property
    def base(self):
        return self.events[-1] if self.events else self.ref + 1

    def key(self, data):
        return data[self.ref].t.strftime("CASE_%Y%m%d%H%M")


def process_groups(data, seg):
    """相邻同向调整按1小时合并，不同单闸先后调整放宽至3小时。"""
    groups = []
    for i in seg:
        h = data[i]
        if not h.event:
            continue
        if groups:
            j = groups[-1][-1]
            prev = data[j]
            direction = change_label(h.dw, h.dn)
            same = direction != "一增一减" and direction == change_label(prev.dw, prev.dn)
            cross = {gate_label(h.dw, h.dn), gate_label(prev.dw, prev.dn)} == set(GATES)
            if same and i - j <= (3 if cross else 1):
                groups[-1].append(i)
                continue
        groups.append([i])
    return groups


def reversals(data, events):
    flags = []
    if len(events) > 1:
        for col, label in [(2, "东山3小时涨幅"), (5, "武定门水位差"), (10, "新河水位差")]:
            values = [cm(data[i].row[col]) for i in range(events[0]-1, events[-1])]
            if min(values) <= -TURN and max(values) >= TURN:
                flags.append(label)
    return "、".join(flags)


def active_cases(data, segments, stats):
    reserved = set()
    cases = []
    for seg in segments:
        occupied_until = -1
        for group in process_groups(data, seg):
            stats["调整过程"] += 1
            first, last = group[0], group[-1]
            left, right = first-4, last+3
            # 即使有断点或其他调整，仍保护该过程在同一连续段内可见的背景。
            reserved.update(range(max(left, seg[0]), min(right, seg[-1])+1))
            if left < seg[0] or right > seg[-1]:
                continue
            stats["完整调整过程"] += 1
            rev = reversals(data, group)
            outside = any(data[i].event for i in (*range(left+1, first), *range(last+1, right+1)))
            if not outside and not rev and left > occupied_until:
                cases.append(Case(left, right, tuple(group)))
                occupied_until = right
                continue
            reasons = []
            a, b = data[first-1].row, data[last].row
            if a[6] != b[6] and a[11] != b[11]:
                reasons.append("两闸均调整")
            if len(group) >= 3:
                reasons.append("至少三次调整")
            if cm(a[2]) >= RAPID:
                reasons.append("3小时上涨至少0.10m")
            if reasons:
                cases.append(Case(left, right, tuple(group), "、".join(reasons), rev))
    return cases, reserved


def pivots(data, left, right):
    """连续两次同向3小时变化达到阈值才确认为一个阶段，取相反阶段间的局部极值。"""
    runs = []
    previous = 0
    for i in range(left+3, right+1):
        rise = cm(data[i].row[2])
        sign = 1 if rise >= TURN else -1 if rise <= -TURN else 0
        if sign and sign == previous:
            if runs and runs[-1][0] == sign:
                runs[-1][2] = i
            else:
                runs.append([sign, i-1, i])
        previous = sign
    for (sign, _, stop), (_, start, _) in zip(runs, runs[1:]):
        yield max(range(max(left, stop-3), start+1), key=lambda i: sign * data[i].row[1])


def holding_cases(data, segments, reserved, stats):
    for seg in segments:
        boundaries = [seg[0], *(i for i in seg if data[i].event), seg[-1]+1]
        for start, stop in zip(boundaries, boundaries[1:]):
            if stop - start < 7:
                continue
            stats["初始维持片段"] += 1
            free = [i for i in range(start, stop) if i not in reserved]
            if len(free) < 8:
                continue
            left, right = free[0], free[-1]
            check(len(free) == right-left+1, "维持片段内部有保留窗口")
            for cut in pivots(data, left, right):
                if cut-left+1 >= 8 and right-cut >= 8:
                    yield Case(left, cut, mixed=bool(list(pivots(data, left, cut))))
                    left = cut+1
            yield Case(left, right, mixed=bool(list(pivots(data, left, right))))


def condition_rows(data, members):
    for i, h in enumerate(data):
        nxt = data[i+1] if i+1 < len(data) and data[i+1].pos else None
        yield {
            "condition_id": h.key, "segment_id": h.sid, "原表行号": i+2,
            **dict(zip(HEAD, h.row)), **h.provenance,
            "3小时涨幅可连续复算": yn(h.pos >= 3),
            "event_id": h.event, "相邻小时武定门变化_孔": h.dw if h.pos else "",
            "相邻小时新河变化_孔": h.dn if h.pos else "",
            "下一工况ID": nxt.key if nxt else "", "关联案例数": len(members[i])
        }


def role(c, i):
    if i < c.ref:
        return "调度前工况"
    if i == c.ref:
        return "决策参考工况"
    if not c.events:
        return "维持运行工况"
    if i in c.events:
        return "调度执行工况"
    return "调整间隔工况" if i < c.base else "调度后工况"


def relation_rows(data, cases):
    for c in cases:
        for i in range(c.left, c.right+1):
            h = data[i]
            main = i in c.events
            label = ""
            if h.event:
                label = "本次调整" if main else "窗口起点既有变化" if i == c.left else "其他调整"
            yield {
                "case_id": c.key(data), "condition_id": h.key, "时序编号": i-c.left+1,
                "工况时间": h.t, "关系类型": role(c, i), "相对参考时刻_h": i-c.ref,
                "相对观察基准_h": i-c.base, "event_id": h.event, "事件归属": label,
                "本次调整序号": c.events.index(i)+1 if main else "",
                "本次调整对象": gate_label(h.dw, h.dn) if main else "",
                "本次调整方向": change_label(h.dw, h.dn) if main else "",
                "本次武定门变化_孔": h.dw if main else "",
                "本次新河变化_孔": h.dn if main else ""
            }


def outcome(data, c, k):
    a, b = c.base, c.base+k
    prefix = f"后{k}h"
    valid = b < len(data) and data[b].segment == data[a].segment
    interference = valid and any(h.event for h in data[a+1:b+1])
    use = valid and (k <= 3 or not interference)
    note = "观测不足" if not valid else "另有调整" if interference else "无其他调整"
    fields = {prefix+"观测状态": note, prefix+"工况ID": data[b].key if use else ""}
    for col, label in [(1, "东山水位变化_m"), (5, "武定门水位差变化_m"), (10, "新河水位差变化_m"),
                       (7, "武定门流量变化_m3s"), (12, "新河流量变化_m3s")]:
        fields[prefix+label] = delta(data[a].row[col], data[b].row[col]) if use else ""
    return fields


def case_rows(data, cases, members):
    for c in cases:
        key = c.key(data)
        ref, base = data[c.ref], data[c.base]
        a, b = ref.row, base.row
        dw, dn = int(b[6]-a[6]), int(b[11]-a[11])
        window = data[c.left:c.right+1]
        adjustments = [data[i] for i in c.events]
        others = sorted(set().union(*members[c.left:c.right+1]) - {key})
        pre = any(h.event for h in data[c.left+1:c.ref+1])
        post = any(h.event for h in data[c.base+1:c.base+4])
        row = {
            "case_id": key, "案例类别": "特殊补充" if c.special else "典型",
            "调度类型": "主动调整" if c.events else "维持运行", "segment_id": ref.sid,
            "开始时间": window[0].t, "结束时间": window[-1].t, "持续时间_h": c.right-c.left,
            "工况数量": len(window), "决策参考时间": ref.t, "参考工况ID": ref.key,
            "参考东山水位_m": a[1], "参考3小时涨幅_m": a[2],
            "参考武定门闸上_m": a[3], "参考武定门闸下_m": a[4], "参考武定门水位差_m": a[5],
            "参考新河闸上_m": a[8], "参考新河闸下_m": a[9], "参考新河水位差_m": a[10],
            "初始武定门开孔数": a[6], "初始新河开孔数": a[11],
            "调度对象": gate_label(dw, dn), "调度方向": change_label(dw, dn),
            "武定门净变化_孔": dw, "新河净变化_孔": dn,
            "最终武定门开孔数": b[6], "最终新河开孔数": b[11],
            "调整次数": len(adjustments),
            "首次调整时间": adjustments[0].t if adjustments else "",
            "末次调整时间": adjustments[-1].t if adjustments else "",
            "调整跨度_h": c.events[-1]-c.events[0] if adjustments else "",
            "调整顺序": " → ".join(gate_label(h.dw, h.dn) + change_label(h.dw, h.dn)
                                for h in adjustments),
            "开孔序列_武定门_新河": " → ".join(f"({h.row[6]},{h.row[11]})" for h in [ref]+adjustments),
            "观察基准时间": base.t, "观察基准工况ID": base.key,
            **outcome(data, c, 1), **outcome(data, c, 3), **outcome(data, c, 6),
            "补充入选原因": c.special, "主窗口时间连续": "是",
            "调整期间反转指标": c.reversal, "维持期复合水情": yn(c.mixed) if not c.events else "",
            "调度前3h有其他调整": yn(pre), "调度后3h有其他调整": yn(post),
            "与其他案例重叠": yn(others), "重叠案例ID": "|".join(others),
            "主窗口流量待核": yn(any(h.provenance[g+"流量提示"] for h in window for g in GATES))
        }
        for gate in GATES:
            field = gate+"流量来源"
            count = Counter(h.provenance[field] for h in window)
            row["参考"+field] = ref.provenance[field]
            for src in ("原值", "估算", "规则补零"):
                row[gate+"主窗口流量"+src+"数"] = count[src]
        yield row


def validate(data, cases, members):
    check(len({h.key for h in data}) == len(data), "重复工况ID")
    check(len({c.key(data) for c in cases}) == len(cases), "重复案例ID")
    seen = set()
    for c in cases:
        k = c.key(data)
        window = data[c.left:c.right+1]
        check(window[0].segment == window[-1].segment and c.base+3 <= c.right, f"{k} 窗口不连续")
        check(data[c.ref].pos >= 3 and c.ref-c.left == 3, f"{k} 缺少参考水情")
        current = set(range(c.left, c.right+1))
        if not c.special:
            check(not (seen & current), f"{k} 典型案例重叠")
            seen.update(current)
        actual = tuple(i for i in range(c.left+1, c.right+1) if data[i].event)
        if c.special:
            actual = tuple(i for i in actual if c.ref < i <= c.base)
        check(c.events == actual, f"{k} 调整时序不符")
        for col, attr in [(6, "dw"), (11, "dn")]:
            net = data[c.base].row[col]-data[c.ref].row[col]
            check(net == sum(getattr(data[i], attr) for i in c.events), f"{k} 净开孔变化不符")
        for i in current:
            members[i].add(k)


def export_tables(path, tables):
    path.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path) as tmp:
        for name, records in zip(FILES, tables):
            target = Path(tmp) / name
            with target.open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(records[0]))
                writer.writeheader()
                writer.writerows(records)
            with target.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                check(reader.fieldnames == list(records[0]), f"{name} 列名不符")
                for n, expected in enumerate(records, 2):
                    check(next(reader, None) == {k: str(v) for k, v in expected.items()},
                          f"{name} 第{n}行回读不符")
                check(next(reader, None) is None, f"{name} 存在多余行")
        for name in FILES:
            (Path(tmp) / name).replace(path / name)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--source", type=Path, default=SOURCE)
    cli.add_argument("--metadata", type=Path, default=META)
    cli.add_argument("--out", type=Path, default=HERE)
    cli.add_argument("--check-only", action="store_true", help="只复算和校验，不写表")
    cli.add_argument("--baseline", action="store_true", help="校验当前项目的基准统计量")
    opt = cli.parse_args()
    data, segments = read_hours(opt.source, opt.metadata)
    stats = Counter({"工况": len(data), "连续段": len(segments), "调整事件": sum(bool(h.event) for h in data)})
    active, reserved = active_cases(data, segments, stats)
    holds = list(holding_cases(data, segments, reserved, stats))
    cases = sorted(active + holds, key=lambda c: c.ref)
    check(cases, "无符合条件的案例，未写表")
    members = [set() for _ in data]
    validate(data, cases, members)
    tables = (list(condition_rows(data, members)), list(case_rows(data, cases, members)),
              list(relation_rows(data, cases)))
    stats.update({"典型调整": sum(not c.special for c in active), "维持": len(holds),
                  "补充": sum(bool(c.special) for c in active), "案例": len(cases),
                  "关联": len(tables[2]), "覆盖工况": sum(bool(m) for m in members),
                  "复合水情": sum(c.mixed for c in holds)})
    check(stats["关联"] == sum(map(len, members)), "关联条数不符")
    if opt.baseline:
        expected = {"工况": 5342, "连续段": 263, "调整事件": 381, "调整过程": 315,
                    "完整调整过程": 265, "初始维持片段": 191, "典型调整": 109, "维持": 114,
                    "补充": 46, "案例": 269, "关联": 4243, "覆盖工况": 4091, "复合水情": 8}
        for label, val in expected.items():
            check(stats[label] == val, f"{label} 原为 {val}，本次 {stats[label]}")
    print(dict(stats))
    if not opt.check_only:
        export_tables(opt.out.resolve(), tables)
        print("已回读校验并保存到", opt.out.resolve())


if __name__ == "__main__":
    main()
