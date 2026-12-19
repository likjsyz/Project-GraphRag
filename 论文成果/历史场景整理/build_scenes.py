"""Build traceable Qinhuai historical scenario batches from data/ only."""

import csv
import json
import math
import re
import zipfile
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.datetime import WINDOWS_EPOCH


OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
DATA = ROOT / 'data'
RIVER = DATA / '秦淮河相关数据'
BOOK = DATA / '工程调度数据.xlsx'
EAST_CSV = RIVER / '站点+水雨情' / '河道水情.csv'
GATES = ('武定门闸', '秦淮新河闸')
STATION_CODES = {'东山': '62702350', '武定门闸': '62702451', '秦淮新河闸': '62702400'}
CSV_GATE = DATA / '武定门闸工情监测数据表.csv'
STATUS_GUIDE = DATA / '武定门闸对应解释.png'
MAX_LAG = timedelta(minutes=5)
SUSPECT_NEW_RIVER_DOWNSTREAM = 88.88
GATE_EXPECTED = {GATES[0]: set(range(1, 7)), GATES[1]: set(range(1, 13))}
BATCHES = {
    '01': '同刻工情齐全且两闸流量都有记录',
    '02': '同刻工情齐全但流量有缺项',
    '03': '工情在参考时刻前5分钟内',
    '04': '水情特征齐全但两闸工情未配齐',
}
ROW = re.compile(rb'<row r="(\d+)"[^>]*>(.*?)</row>', re.S)
NUMERIC_CELL = re.compile(rb'<c r="([ACDE])\d+"[^>]*>\s*<v>([-+\d.eE]+)</v>\s*</c>')
TIME_CELL = re.compile(rb'<c r="C\d+"[^>]*>\s*<v>([\d.]+)</v>\s*</c>')


def source(path, line, sheet=None):
    ref = {'file': path.relative_to(ROOT).as_posix(), 'line': line}
    if sheet:
        ref['sheet'] = sheet
    return ref


def timestamp(value):
    if isinstance(value, datetime):
        return value.replace(microsecond=0)
    return datetime.fromisoformat(value.strip().replace('/', '-')).replace(microsecond=0)


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def add_record(index, at, values, ref, audit, tier):
    group = index.setdefault(at, {'values': values, 'source': ref, 'tier': tier, 'ambiguous': False})
    if group['source'] == ref:
        return group
    if group['tier'] == tier and group['values'] != values:
        group['ambiguous'] = True
        audit['同来源同时间有不同记录'] += 1
    elif group['tier'] == tier:
        audit['同来源同值重复记录'] += 1
    return group


def load_water(audit):
    indices = {name: {} for name in STATION_CODES}
    book = load_workbook(BOOK, read_only=True, data_only=True)
    try:
        for name, index in indices.items():
            for row, cells in enumerate(book[name].values, 1):
                if not isinstance(cells[0], datetime):
                    continue
                values = tuple(map(number, cells[1:]))
                add_record(index, timestamp(cells[0]), values, source(BOOK, row, name), audit, '汇总表')
    finally:
        book.close()

    for name, index in indices.items():
        path = EAST_CSV if name == '东山' else RIVER / f'{name}历史水情.csv'
        columns = ['Z', 'Q'] if name == '东山' else ['UPZ', 'DWZ', 'TGTQ']
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                if row['STCD'] != STATION_CODES[name] or not row['TM']:
                    continue
                at = timestamp(row['TM'])
                values = tuple(number(row[col]) for col in columns)
                required = 1 if name == '东山' else 2
                if any(v is None for v in values[:required]):
                    continue
                existing = index.get(at)
                ref = source(path, reader.line_num)
                if existing is None or any(v is None for v in existing['values'][:required]):
                    if existing and existing['tier'] == '汇总表':
                        index.pop(at)
                    result = add_record(index, at, values, ref, audit, '站点原表')
                    if result['source'] == ref:
                        audit[f'{name}原表补齐水情'] += 1
                elif existing['tier'] == '站点原表':
                    add_record(index, at, values, ref, audit, '站点原表')
                else:
                    if existing['values'][:required] != values[:required]:
                        existing['ambiguous'] = True
                        audit[f'{name}两源水位不一致'] += 1
                    elif name in GATES and values[-1] is not None:
                        previous = existing.get('flow_value', existing['values'][-1])
                        if previous is None:
                            existing.update(flow_value=values[-1], flow_source=ref)
                        elif previous != values[-1]:
                            existing['flow_conflict'] = True
                            audit[f'{name}两源流量不一致'] += 1
    return indices


def excel_rows(path, times):
    with zipfile.ZipFile(path) as archive, archive.open('xl/worksheets/sheet1.xml') as stream:
        if b'date1904="1"' in archive.read('xl/workbook.xml'):
            raise ValueError(f'Unexpected Excel date system: {path}')
        tail = b''
        while chunk := stream.read(4 * 1024 * 1024):
            block = tail + chunk
            stop = block.rfind(b'</row>') + 6
            if stop < 6:
                tail = block
                continue
            block, tail = block[:stop], block[stop:]
            for match in TIME_CELL.finditer(block):
                seconds = round(float(match[1]) * 86400)
                first = bisect_left(times, seconds)
                if first == len(times) or times[first] - seconds > MAX_LAG.total_seconds():
                    continue
                start = block.rfind(b'<row ', 0, match.start())
                record = ROW.match(block, start)
                if record is None:
                    raise ValueError(f'Expected worksheet row in {path}')
                fields = {k.decode(): number(v.decode()) for k, v in NUMERIC_CELL.findall(record[2])}
                yield (WINDOWS_EPOCH + timedelta(seconds=seconds), int(record[1]), fields.get('A'),
                       fields.get('D'), fields.get('E'))


def load_gate(name, wanted, audit):
    times = [round((x - WINDOWS_EPOCH).total_seconds()) for x in wanted]
    snapshots = defaultdict(dict)
    bad = set()

    def add(at, line, hole, state, height, path, sheet=None):
        if hole is None or int(hole) != hole or int(hole) not in GATE_EXPECTED[name] or state not in (0, 1) or height is None:
            audit[f'{name}无效逐孔行'] += 1
            return
        key = (at, path)
        previous = snapshots[key].get(int(hole))
        if previous and (previous['state'], previous['height_raw']) != (state, height):
            bad.add(key)
        elif previous is None:
            snapshots[key][int(hole)] = {'state': int(state), 'height_raw': height, 'source': source(path, line, sheet)}

    path = RIVER / f'{name}历史工情.xlsx'
    for at, line, hole, state, height in excel_rows(path, times):
        add(at, line, hole, state, height, path, path.stem)

    if name == GATES[0]:
        with CSV_GATE.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                if row['STCD'] != STATION_CODES[name] or not row['TM']:
                    continue
                at = timestamp(row['TM'])
                first = bisect_left(wanted, at)
                if first < len(wanted) and wanted[first] - at <= MAX_LAG:
                    add(at, reader.line_num, number(row['HLNO']), number(row['QBZT']), number(row['KG']), CSV_GATE)

    valid = {}
    for (at, path), holes in snapshots.items():
        if set(holes) != GATE_EXPECTED[name] or (at, path) in bad:
            audit[f'{name}工情快照缺孔或冲突'] += 1
            continue
        previous = valid.get(at)
        if previous and any((v['state'], v['height_raw']) !=
                            (previous['holes'][k]['state'], previous['holes'][k]['height_raw'])
                            for k, v in holes.items()):
            valid[at] = None
            audit[f'{name}工情跨源冲突'] += 1
            continue
        if at not in valid or (previous and path == CSV_GATE):
            valid[at] = {'time': at.isoformat(sep=' '), 'holes': holes,
                         'status_1_count': sum(v['state'] == 1 for v in holes.values()),
                         'meaning_verified': path == CSV_GATE and STATUS_GUIDE.is_file()}
    known = sorted(at for at, snapshot in valid.items() if snapshot)

    def find(at):
        i = bisect_right(known, at) - 1
        if i < 0 or at - known[i] > MAX_LAG or (at in valid and valid[at] is None):
            return None
        return {**valid[known[i]], 'lag_seconds': int((at - known[i]).total_seconds())}

    return find


FIELDS = ['场景ID', '参考时刻', '批次', '东山水位', '东山3小时涨幅', '武定门闸上', '武定门闸下', '武定门水位差',
          '秦淮新河闸上', '秦淮新河闸下', '秦淮新河水位差', '武定门状态1孔数', '秦淮新河状态1孔数',
          '武定门工情滞后秒', '秦淮新河工情滞后秒', '武定门总流量原值', '秦淮新河总流量原值']


def good(record, count):
    return record and not record['ambiguous'] and all(v is not None for v in record['values'][:count])


def flow(record):
    if record.get('flow_conflict'):
        return {'value': None, 'quality': '两源记录不一致'}
    value = record.get('flow_value', record['values'][-1])
    return {'value': value, 'source': record.get('flow_source', record['source']) if value is not None else None}


def make_scene(at, water, joins):
    east, back = water['东山'][at], water['东山'][at - timedelta(hours=3)]
    a, b = [water[g][at] for g in GATES]
    aw, bw = [joins[g](at) for g in GATES]
    if aw is None or bw is None:
        batch = '04'
    elif aw['lag_seconds'] or bw['lag_seconds']:
        batch = '03'
    elif all(flow(item)['value'] is not None for item in (a, b)):
        batch = '01'
    else:
        batch = '02'
    a_up, a_down = a['values'][:2]
    b_up, b_down = b['values'][:2]
    features = {'东山水位': east['values'][0], '东山3小时涨幅': round(east['values'][0] - back['values'][0], 4),
                '武定门闸上': a_up, '武定门闸下': a_down, '武定门水位差': round(a_up - a_down, 4),
                '秦淮新河闸上': b_up, '秦淮新河闸下': b_down, '秦淮新河水位差': round(b_up - b_down, 4)}
    later = at + timedelta(hours=1)
    after = water['东山'].get(later)
    result = {'场景ID': f'QHH-{at:%Y%m%d-%H%M%S}', '参考时刻': at.isoformat(sep=' '), '批次': batch,
              '工况特征': features,
              '水情来源': {'东山': east['source'], '东山前三小时': back['source'], GATES[0]: a['source'], GATES[1]: b['source']},
              '逐孔工情': {GATES[0]: aw, GATES[1]: bw}, '总过闸流量原值': {GATES[0]: flow(a), GATES[1]: flow(b)},
              '一小时后观测': {'time': later.isoformat(sep=' '), '东山水位': after['values'][0],
                             '东山来源': after['source'], '逐孔工情': {g: joins[g](later) for g in GATES}} if good(after, 1) else None}
    return result


def csv_row(scene):
    result = {**{k: scene[k] for k in FIELDS[:3]}, **scene['工况特征']}
    for head, gate in zip(('武定门', '秦淮新河'), GATES):
        snap = scene['逐孔工情'][gate]
        result.update({f'{head}状态1孔数': snap['status_1_count'] if snap else None,
                       f'{head}工情滞后秒': snap['lag_seconds'] if snap else None,
                       f'{head}总流量原值': scene['总过闸流量原值'][gate]['value']})
    return result


def main():
    audit = Counter()
    water = load_water(audit)
    times = set.intersection(*(set(index) for index in water.values()))
    anchors = sorted(at for at in times if good(water['东山'][at], 1)
                     and good(water['东山'].get(at - timedelta(hours=3)), 1)
                     and all(good(water[g][at], 2) for g in GATES))
    suspect = {at for at in anchors if water[GATES[1]][at]['values'][1] == SUSPECT_NEW_RIVER_DOWNSTREAM}
    rejects = [{'参考时刻': at.isoformat(sep=' '), '字段': '秦淮新河闸下', '原值': SUSPECT_NEW_RIVER_DOWNSTREAM,
                '原因': '反复出现且与其余闸下水位量级明显不同，待核实字段字典或原始记录',
                '来源': water[GATES[1]][at]['source']} for at in sorted(suspect)]
    (OUT / '待核水位.json').write_text(json.dumps(rejects, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    anchors = [at for at in anchors if at not in suspect]
    wanted = sorted(set(anchors) | {at + timedelta(hours=1) for at in anchors})
    joins = {g: load_gate(g, wanted, audit) for g in GATES}
    counts, years, days = Counter(), defaultdict(Counter), defaultdict(set)
    for batch, description in BATCHES.items():
        name = OUT / f'{batch}_{description}'
        with name.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as table, \
                name.with_suffix('.jsonl').open('w', encoding='utf-8') as records:
            writer = csv.DictWriter(table, FIELDS)
            writer.writeheader()
            for at in anchors:
                doc = make_scene(at, water, joins)
                if doc['批次'] != batch:
                    continue
                writer.writerow(csv_row(doc))
                records.write(json.dumps(doc, ensure_ascii=False) + '\n')
                counts[batch] += 1
                years[batch][at.year] += 1
                days[batch].add(at.date())
    audit_report = {'三处时点交集': len(times), '满足水情及3小时前基线': len(anchors),
                    '隔离的疑似异常水位时点': len(rejects),
                    '分批统计': {b: {'样本': counts[b], '覆盖天数': len(days[b]), '年份': dict(sorted(years[b].items()))} for b in BATCHES},
                    '来源核验统计': dict(audit)}
    (OUT / '整理统计.json').write_text(json.dumps(audit_report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(audit_report, ensure_ascii=False))


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    main()
