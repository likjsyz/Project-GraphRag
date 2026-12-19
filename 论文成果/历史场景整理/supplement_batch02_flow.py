"""Estimate missing batch 02 gate flows using comparable observations from data/."""

import csv
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from openpyxl import load_workbook

from build_scenes import BATCHES, BOOK, GATES, OUT, load_gate, number, source, timestamp


LEVEL_LIMIT = 0.25
HEAD_LIMIT = 0.15
RELATIVE_OPENING_LIMIT = 0.10
MIN_REFERENCE_DAYS = 3
MAX_REFERENCE_DAYS = 5
MIN_VALIDATION_DAYS = 3
DATE_BUFFER = timedelta(days=3)
BATCH_INPUT = OUT / f'02_{BATCHES["02"]}'
RESULT = OUT / '02_流量估算补充'
VALIDATION_REPORT = OUT / '02_流量估算验证.json'
WATER_COLUMNS = {
    '武定门闸': ('武定门闸上', '武定门闸下', '武定门'),
    '秦淮新河闸': ('秦淮新河闸上', '秦淮新河闸下', '秦淮新河'),
}


@dataclass(frozen=True)
class GateObservation:
    at: datetime
    upstream: float
    downstream: float
    work: dict
    states: tuple
    openings: tuple
    work_file: str
    flow: float | None = None
    flow_source: dict | None = None

    @property
    def head(self):
        return round(self.upstream - self.downstream, 6)

    @property
    def group(self):
        return self.work_file, self.states, sign(self.head)


def sign(value):
    return (value > 0) - (value < 0)


def make_observation(at, upstream, downstream, work, flow=None, flow_source=None):
    holes = [work['holes'][key] for key in sorted(work['holes'], key=int)]
    return GateObservation(at, upstream, downstream, work,
                           tuple(hole['state'] for hole in holes),
                           tuple(hole['height_raw'] for hole in holes),
                           holes[0]['source']['file'], flow, flow_source)


def reference_records(book, gate, audit):
    rows = {}
    conflicts = set()
    sheet_rows = enumerate(book[gate].values, 1)
    _, header = next(sheet_rows)
    if tuple(header[:4]) != ('时间', '闸上水位', '闸下水位', '总过闸流量'):
        raise ValueError(f'Unexpected water record format: {gate} {header}')
    for line, cells in sheet_rows:
        at = cells[0]
        if not isinstance(at, datetime):
            continue
        at = timestamp(at)
        values = tuple(map(number, cells[1:4]))
        if at in rows and rows[at][0] != values:
            conflicts.add(at)
        rows.setdefault(at, (values, line))
    complete = {at: (values, line) for at, (values, line) in rows.items()
                if at not in conflicts and None not in values and 88.88 not in values[:2]}
    audit[f'{gate}汇总表相冲突时刻'] = len(conflicts)
    find_work = load_gate(gate, sorted(complete), audit)
    references = []
    for at, ((upstream, downstream, flow), line) in complete.items():
        work = find_work(at)
        if work and work['lag_seconds'] == 0:
            references.append(make_observation(at, upstream, downstream, work, flow, source(BOOK, line, gate)))
    return references


def match_distance(target, candidate):
    differences = (
        abs(target.upstream - candidate.upstream) / LEVEL_LIMIT,
        abs(target.downstream - candidate.downstream) / LEVEL_LIMIT,
        abs(target.head - candidate.head) / HEAD_LIMIT,
    )
    if max(differences) > 1.000001:
        return None
    openings = []
    for current, reference in zip(target.openings, candidate.openings, strict=True):
        if current == reference:
            openings.append(0.0)
            continue
        if not current or not reference or sign(current) != sign(reference):
            return None
        difference = abs(current - reference) / (abs(current) * RELATIVE_OPENING_LIMIT)
        if difference > 1.000001:
            return None
        openings.append(difference)
    return sum(differences) + statistics.mean(openings)


def week_of(at):
    return at.date() - timedelta(days=at.weekday())


def match(target, grouped, holdout=False):
    options = []
    for candidate in grouped.get(target.group, ()):
        if abs(target.at - candidate.at) < DATE_BUFFER or (holdout and week_of(target.at) == week_of(candidate.at)):
            continue
        distance = match_distance(target, candidate)
        if distance is not None:
            options.append((distance, candidate))
    chosen = {}
    for distance, candidate in sorted(options, key=lambda item: (item[0], item[1].at)):
        chosen.setdefault(candidate.at.date(), (distance, candidate))
        if len(chosen) == MAX_REFERENCE_DAYS:
            break
    if len(chosen) < MIN_REFERENCE_DAYS:
        return None, '不足3个参考日期'
    selected = list(chosen.values())
    values = [record.flow for _, record in selected]
    if min(values) < 0 < max(values):
        return None, '相似案例流向记录不一致'
    return (statistics.median(values), selected), None


def error_stats(validation_rows):
    errors = [row['绝对误差原值'] for row in validation_rows]
    return {
        '通过匹配的盲测时点': len(errors),
        '通过匹配的盲测日期': len({row['时刻'][:10] for row in validation_rows}),
        '平均绝对误差原值': round(statistics.mean(errors), 3) if errors else None,
        '绝对误差中位数原值': round(statistics.median(errors), 3) if errors else None,
        '最大绝对误差原值': round(max(errors), 3) if errors else None,
    }


def validate(reference_pool, grouped):
    by_group = defaultdict(list)
    for record in reference_pool:
        matched, _ = match(record, grouped, holdout=True)
        if matched:
            estimate, selected = matched
            by_group[record.group].append({
                '时刻': record.at.isoformat(sep=' '), '原始流量': record.flow,
                '估算流量': estimate, '绝对误差原值': round(abs(estimate - record.flow), 6),
                '原始流量来源': record.flow_source,
                '参考时刻': [item.at.isoformat(sep=' ') for _, item in selected],
            })
    return by_group


def estimate_scene(scene, gate, grouped, validation):
    original = scene['总过闸流量原值'][gate]
    if original['value'] is not None:
        return {'状态': '原始流量已有', '估算值': None}
    if original.get('quality'):
        return {'状态': '原始流量冲突待核', '估算值': None}
    upstream, downstream, _ = WATER_COLUMNS[gate]
    features = scene['工况特征']
    target = make_observation(timestamp(scene['参考时刻']), features[upstream], features[downstream],
                              scene['逐孔工情'][gate])
    matched, reason = match(target, grouped)
    if reason:
        return {'状态': reason, '估算值': None}
    checks = error_stats(validation.get(target.group, ()))
    if checks['通过匹配的盲测日期'] < MIN_VALIDATION_DAYS:
        return {'状态': '同组留周盲测日期不足', '估算值': None, '同组盲测': checks}
    estimate, selected = matched
    flows = [record.flow for _, record in selected]
    return {
        '状态': '已估算', '估算值': estimate, '参考最小值': min(flows), '参考最大值': max(flows),
        '参考日期数': len(selected), '同组盲测': checks,
        '参考记录': [
            {'时刻': record.at.isoformat(sep=' '), '原始流量': record.flow, '流量来源': record.flow_source,
             '闸上水位': record.upstream, '闸下水位': record.downstream, '逐孔工情': record.work['holes'],
             '距离': round(distance, 6)}
            for distance, record in selected
        ],
    }


def write_results(scenes, estimates):
    with BATCH_INPUT.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as incoming, \
            RESULT.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as outgoing:
        reader = csv.DictReader(incoming)
        suffixes = ('估算总流量', '估算状态', '参考流量最小值', '参考流量最大值', '参考日期数', '同组盲测平均绝对误差')
        fields = [f'{WATER_COLUMNS[gate][2]}{suffix}' for gate in GATES for suffix in suffixes]
        writer = csv.DictWriter(outgoing, [*reader.fieldnames, *fields])
        writer.writeheader()
        for row in reader:
            for gate in GATES:
                item = estimates[gate][row['场景ID']]
                prefix = WATER_COLUMNS[gate][2]
                values = (item['估算值'], item['状态'], item.get('参考最小值'), item.get('参考最大值'),
                          item.get('参考日期数'), item.get('同组盲测', {}).get('平均绝对误差原值'))
                row.update({f'{prefix}{suffix}': value for suffix, value in zip(suffixes, values, strict=True)})
            writer.writerow(row)
    with RESULT.with_suffix('.jsonl').open('w', encoding='utf-8', newline='\n') as outgoing:
        for scene in scenes:
            scene['流量估算'] = {gate: estimates[gate][scene['场景ID']] for gate in GATES}
            outgoing.write(json.dumps(scene, ensure_ascii=False) + '\n')


def main():
    audit = Counter()
    with BATCH_INPUT.with_suffix('.jsonl').open(encoding='utf-8') as stream:
        scenes = [json.loads(line) for line in stream]
    estimates = {}
    gates_report = {}
    book = load_workbook(BOOK, read_only=True, data_only=True)
    try:
        for gate in GATES:
            pool = reference_records(book, gate, audit)
            grouped = defaultdict(list)
            for record in pool:
                grouped[record.group].append(record)
            validation = validate(pool, grouped)
            by_scene = {scene['场景ID']: estimate_scene(scene, gate, grouped, validation) for scene in scenes}
            estimates[gate] = by_scene
            gates_report[gate] = {
                '参考池同刻样本': len(pool), '参考池日期数': len({record.at.date() for record in pool}),
                '估算结果': dict(Counter(item['状态'] for item in by_scene.values())),
                '盲测总览': error_stats([row for rows in validation.values() for row in rows]),
                '盲测详情': [
                    {'工情来源': file, '逐孔状态': states, '水位差符号': direction,
                     **error_stats(rows), '记录': rows}
                    for (file, states, direction), rows in validation.items()
                ],
            }
    finally:
        book.close()
    covered = [scene for scene in scenes if any(estimates[gate][scene['场景ID']]['状态'] == '已估算' for gate in GATES)]
    both = sum(all(scene['总过闸流量原值'][gate]['value'] is not None or
                   estimates[gate][scene['场景ID']]['状态'] == '已估算' for gate in GATES) for scene in covered)
    report = {
        '批次02场景数': len(scenes), '至少新增一闸估算的场景数': len(covered),
        '估算后双闸都有记录值或估算值的场景数': both,
        '批次02东山最高水位': max(scene['工况特征']['东山水位'] for scene in scenes),
        '获得估算的场景东山最高水位': max((scene['工况特征']['东山水位'] for scene in covered), default=None),
        '口径': {
            '参考流量': source(BOOK, 1)['file'], '流量单位': '沿用同一工作表原数值口径，单位待项目元数据确认',
            '匹配': '同闸同工情文件，逐孔状态完全一致，水位差同号，逐孔开高以原值比较',
            '闸上和闸下水位各自最大差': LEVEL_LIMIT, '水位差最大差': HEAD_LIMIT,
            '逐孔开高最大相对差': RELATIVE_OPENING_LIMIT,
            '不同参考日期数上下限': [MIN_REFERENCE_DAYS, MAX_REFERENCE_DAYS],
            '排除目标前后时长_天': DATE_BUFFER.days, '盲测': '按自然周留出并排除目标前后3天，作为时间块近似',
            '同组盲测日期数下限': MIN_VALIDATION_DAYS,
            '估算': '匹配流量中位数，参考范围为匹配样本最小至最大值',
        },
        '两闸结果': gates_report, '来源核验': dict(audit),
    }
    write_results(scenes, estimates)
    VALIDATION_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('两闸结果', '来源核验')}, ensure_ascii=False))
    for gate, item in gates_report.items():
        print(gate, item['参考池同刻样本'], item['估算结果'], item['盲测总览'])


if __name__ == '__main__':
    main()
