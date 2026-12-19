from pathlib import Path
from collections import defaultdict,Counter
import csv,hashlib
OUT=Path(__file__).resolve().parents[1]
ROOT=OUT.parents[1]
SRC=ROOT/'information'
WORK=OUT/'附表'
WORK.mkdir(exist_ok=True)
def save(name,body):
    (OUT/name).write_text(body.strip()+'\n',encoding='utf-8')
def table(name,rows):
    with (WORK/name).open('w',encoding='utf-8-sig',newline='') as s: csv.writer(s).writerows(rows)
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
# 编号固定，按文件名和路径核对，新增文件不改变原编号。
registry="""
01 南京水系.jpg|空间辅助|南京城区两口位置，不据图定流向
02 历史工况表.csv|主数据|condition_id，全部时刻、原表行号、流量质量、相邻变化
03 历史调度案例表.csv|主数据|case_id，参考与基准、案例摘要、后续读数
04 案例工况关联表.csv|主数据|case_id + condition_id，阶段与事件归属
05 武定门闸.pdf|工程文献|刊59页引言、60页图1、61页§3.4。按版面核6孔
06 水闸运行管理办法.docx|内容复本|与42同一规章，转载日期不作为新版本
07 秦淮河流域图.jpg|空间辅助|左上东山与两出口，地图不证明传播时间
08 02-2022*pdf|年度预案|正文1–2页范围与启用、5页预警、6页常规调度、17页权限、19页高程
09 20230617*svg|过程参考|SvgjsText1046、1074，孔数相同开高不同
10 20230715*svg|过程参考|SvgjsText1091、1169、1190，分报告、通知、建议
11 20230718*svg|过程参考|SvgjsText1042，约值与上下游平衡
12 20230822*svg|待核|标题与正文日期不一致，禁止自动对齐
13 执行的调度规则.jpg|候选规则|上中下三个分支，未来三天最高水位，来源与边界待核
14 武定门闸历史工情.xlsx|逐孔核验|同名表 A:H，站点编号为设备侧编码，开高单位待核
15 武定门闸历史水情.csv|水情核验|STCD 62702451，按 TM 核 UPZ、DWZ、TGTQ，保留源行
16 秦淮新河闸历史工情.xlsx|逐孔核验|同名表 A:H，禁止直接汇总各孔流量列
17 秦淮新河闸历史水情.csv|水情核验|STCD 62702400，按 TM 保留同刻多记录
18 堰闸水情.csv|外部时段|STCD/TM/UPZ/DWZ/TGTQ，非本批两闸同年来源
19 水库水情.csv|范围外|本版不建水库调度对象
20 河道水情.csv|外部时段|东山 STCD 62702350 的 TM、Z，不含案例年
21 泵站水情.csv|范围外|不把泵站流量当闸流量
22 潮位水情.csv|外部时段|南京 60116200 的 TM、TDZ，无案例期同步潮位
23 站点.csv|主数据|STCD、STNM、STTP、RVNM、DTMNM、LGTD、LTTD、alias
24 雨情.csv|外部时段|TM、DRP、INTV，实测降雨不代替预报
25 02_水闸技术*pdf|复本|同44
26 03_*html|线索|备案页不作为条文
27 04_*html|线索|备案页不作为字段字典
28 13_*html|复本|同41
29 14_*html|复本|同40
30 15_*pdf|复本|同43
31 18_*html|复本|同42
32 2023市*doc|市级方案|宁政办发〔2023〕20号，《南京市防御洪水方案》§3.3（6）、§5.1、§5.3
33 2024市*doc|复本|同32，未取得独立2024版本
34 20_*html|线索|备案页不作为字段字典
35 下载核验.json|溯源|仅核验下载信息
36 市突发*doc|复本|同47
37 秦淮河补充资料/来源台账.txt|溯源|数据字典、预报时点等缺项，台账日期早于部分补件
38 省政府*pdf|复本|同46
39 统筹*pdf|研究方案|杨子桐等，刊77页§3.4及图7，只作研究性条件与方案
40 武定门节制闸*html|工程资料|2019-02-19 正文首段、图注，建设时间、任务、别称
41 秦淮新河水利枢纽*html|工程资料|2019-04-28 正文首段，枢纽组成及闸参数
42 水利部水闸*html|管理依据|下半《水闸运行管理办法》16–18、22条，区分批准方案、指令、操作记录
43 水文原始*pdf|字段参照|DB32/T 5340—2026 §6.2.5 表24，正文31–32页
44 水闸技术*pdf|管理参照|SL/T 75—2024 §2.1.2–2.1.5、§2.4.8、附录A
45 补充资料/来源台账.txt|溯源|第1–6项原始链接与校验摘要
46 2021*pdf|背景|规划文本不生成运行规则
47 2020-06*doc|对照版本|宁政办发〔2020〕22号，附件《南京市防御洪水方案》§3.3（6）
"""
files={};info={}; hashes={}
for line in registry.strip().splitlines():
    key,rest=line.split(' ',1)
    pattern,kind,why=rest.split('|')
    f,=SRC.rglob(pattern)
    files[key]=f
    info[key]=(kind,why)
    hashes[key]=sha(f)
assert len(set(files.values()))==47
for key,pat,kind,why in [
 ('M1','outputs/01a27985*/build_cases.py','加工算法','source_fields、read_hours、role、relation_rows、outcome、case_rows、validate'),
 ('M2','data/东山水位与两闸工况_完整版_含估算.xlsx','上游输入','工况明细 A:M，原表行号'),
 ('M3','outputs/01a27328*/一站两闸_工况与流量来源_全量估算版.jsonl','上游输入','时间、流量来源，更新与复算以 M1 为准'),
 ('L1','相关论文/*冯钧.pdf','方法参考','§5.2 图9、10，条件与方案追溯'),
 ('L2','相关论文/*联合调度知识图谱构建与应用研究_黄艳.pdf','方法参考','§1.4 图5，目标与多工程方案'),
 ('L3','相关论文/*张福信.pdf','方法参考','第五章表5-3，工程与站点关联')]:
    files[key],=ROOT.glob(pat);info[key]=(kind,why);hashes[key]=sha(files[key])
duplicates={'25':'44','28':'41','29':'40','30':'43','31':'42','33':'32','36':'47','38':'46'}
for k,v in duplicates.items(): assert hashes[k]==hashes[v],(k,v)
assert len({v for k,v in hashes.items() if k.isdigit()})==39
def get(k):
    with files[k].open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
H,C,J=[get(k) for k in ['02','03','04']]
if __name__=='__main__':
    table('文件索引.csv',[['编号','项目相对路径','用途','具体位置或限制','相同字节归并至','SHA256']]+[[k,v.relative_to(ROOT).as_posix(),*info[k],duplicates.get(k,''),hashes[k]] for k,v in files.items()])
    print(OUT,len(files))
