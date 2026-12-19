from sources import *
from markdown import markdown
from html import escape as esc
from urllib.parse import quote,unquote
import re
from html.parser import HTMLParser
def url(s):return quote(s,safe='/#.-_')
def link(rel,label):return '<a href="'+url(rel)+'">'+esc(label)+'</a>'
def md(path,stage):
 body=(OUT/path).read_text(encoding='utf-8')
 if stage=='design':
  body=re.sub(r'```text.*?```','[查看总览图](本体总览.svg)',body,count=1,flags=re.S)
 if stage=='why':
  idx=iter('ABCDEF')
  body=re.sub(r'^## [2-7]　',lambda x: '<a class="anchor" id="why-'+next(idx)+'"></a>\n\n'+x.group(),body,flags=re.M)
 s=markdown(body,extensions=['tables','fenced_code'])
 for a,b in [('01_本体设计.md','#design'),('02_设计依据与文件对照.md','#why'),('附表/实例查询.md','#queries'),('附表/文件索引.csv','#files'),('附表/历史三表字段映射.csv','#mapping'),('附表/本体词典.csv','#dict')]:
  s=s.replace('href="'+a+'"','href="'+b+'"')
 return s.replace('<table>','<div class="wrap"><table>').replace('</table>','</table></div>')
def diagram(active=False):
 els=[]
 def add(x):els.append(x)
 def txt(x,y,t,c='#193645',size=16,w=500):
  add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{c}" text-anchor="middle">{esc(t)}</text>')
 def node(x,y,t,sub,mod,col,fill):
  if active:add(f'<a href="#why-{mod}">')
  add(f'<rect x="{x-79}" y="{y-33}" rx="7" width="158" height="66" fill="{fill}" stroke="{col}"/>')
  txt(x,y-4,t,col,17,700);txt(x,y+18,sub,'#405866',13)
  if active:add('</a>')
 def edge(d,tx,ty,t):
  add(f'<path d="{d}" fill="none" stroke="#627984" stroke-width="1.4" marker-end="url(#tip)"/>')
  txt(tx,ty,t,'#405866',13)
 add('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 448" role="img" aria-label="一站两闸调度本体。规则和历史通过工程、指标关联。" font-family="Microsoft YaHei, sans-serif"><defs><marker id="tip" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0 L7 3.5 L0 7 Z" fill="#627984"/></marker></defs><rect width="1080" height="448" rx="12" fill="#f7f9fa"/>')
 colors={'A':('#114864','#e0eff7'),'B':('#114864','#e0eff7'),'C':('#784313','#fff4df'),'D':('#784313','#fff4df'),'E':('#086053','#def3ef'),'F':('#454861','#f0eff7')}
 for x,y,t,sub,m in [(120,75,'条件表达式','组合逻辑 · 比较项','C'),(400,75,'调度规则','版本 · 时段 · 场景','C'),(680,75,'调度方案','目标 · 权限','D'),(960,75,'规定措施','动作 · 原文限定','D'),(120,213,'指标定义','对象 · 位置 · 口径','B'),(400,213,'指标取值','数值 · 质量 · 来源','B'),(680,213,'监测站','东山站 / 闸测站','A'),(960,213,'节制闸','武定门 / 秦淮新河','A'),(120,350,'历史案例','参考点 · 观察基准','E'),(400,350,'历史工况','同段整点序列','B'),(680,350,'开孔变化事件','相邻小时检出','E'),(960,350,'单闸变化','有符号孔数差','E')]:
  node(x,y,t,sub,m,*colors[m])
 for a in [('M321 75H201',260,65,'触发条件'),('M479 75H599',540,65,'对应方案'),('M759 75H879',820,65,'包含措施'),('M120 108V178',180,149,'原子条件取指标'),('M960 108V178',999,149,'作用于'),('M321 213H201',260,202,'取值指标'),('M881 202H761',820,191,'参考站'),('M759 225H879',820,244,'监测闸'),('M400 317V248',445,288,'包含取值'),('M960 317V248',1005,288,'变化对象'),('M199 350H319',260,337,'经案例步骤'),('M479 350H599',540,337,'检出事件'),('M759 350H879',820,337,'包含变化')]:edge(*a)
 if active:add('<a href="#why-F">')
 add('<rect x="41" y="403" width="998" height="32" rx="5" fill="#e9e9f1"/>')
 txt(540,425,'来源与证据    ·    规则、工程参数、案例及过程记载    →    条款 / 表行 / 图元    →    文件版本与路径','#38405c',14,600)
 if active:add('</a>')
 add('</svg>')
 return ''.join(els)
save('本体总览.svg',diagram())
def tablepage(filename,tab,title,infoText):
 with (WORK/filename).open(encoding='utf-8-sig') as f: data=list(csv.reader(f))
 rows=data[1:];headers=data[0]
 if tab=='files':headers=['编号','文件及相对路径','用途','可核查位置','同件归并']
 def tr(r):
  id=''
  if tab=='files':
   k=r[0];id=' id="ref-'+k+'"'
   r=[k,link('../../'+r[1],files[k].name)+'<small>'+esc(str(files[k].parent.relative_to(ROOT)))+'</small>',esc(r[2]),esc(r[3]),r[4] or '—']
  else:
   r=list(map(esc,r))
   ix=7 if tab=='dict' else 0
   r[ix]=' '.join(link('#ref-'+k,k) for k in r[ix].split(','))
  return '<tr'+id+'>'+''.join('<td>'+s+'</td>' for s in r)+'</tr>'
 return f'<h1>{title}</h1><p>{infoText}　{link("附表/"+filename,"打开 CSV")}</p><div class="filter"><input type="search" placeholder="输入中文、英文标识或文件编号筛选" aria-label="筛选{title}"><output>{len(rows)} 条</output></div><div class="wrap"><table><thead><tr>'+''.join('<th>'+esc(s)+'</th>' for s in headers)+'</tr></thead><tbody>'+''.join(tr(r) for r in rows)+'</tbody></table></div>'
items=[('home','总览'),('design','本体设计'),('why','设计依据'),('dict','本体词典'),('mapping','字段映射'),('files','文件索引'),('queries','实例查询')]
nav=''.join(f'<a href="#{k}">{label}</a>' for k,label in items)
home='<p class="eyebrow">秦淮河流域　 /　第三章　领域知识模式</p><h1>一站两闸调度知识图谱本体</h1><p>东山站提供水位参考。两闸的规定措施与实际变化分别记录，通过工程和指标关联。</p><div class="scroll">'+diagram(True)+'</div><p class="caption">图为主干路径。点击方框可查看该部分的设计理由与文件依据。蓝色为工程与观测，金色为规则与方案，绿色为案例与事件。</p>'
home+='<div class="cards">'+''.join(f'<a href="#why-{k}"><b>{k}　{t}　↗</b><span>{w}</span></a>' for k,t,w in [('A','工程、站点与河网','两条同名的武定门闸站码如何区分？'),('B','指标与历史工况','实况、涨幅与三日预报有何差别？'),('C','规则条件与时段','同为东山水位，为什么有多个阈值？'),('D','方案、目标与权限','优先开启能否推断实际操作顺序？'),('E','历史案例与变化','同一时刻为何有多个案例角色？'),('F','来源与过程记录','如何区分通知、建议和现场记录？')])+'</div>'
home+='<p>29 个类　·　40 种对象关系　·　84 个数据属性　·　116 列历史表映射</p><p>'+ '　 /　 '.join(link(p,n) for p,n in [('03_本体.ttl','OWL 本体'),('04_约束.ttl','SHACL 约束'),('05_实例.ttl','实例数据'),('附表/实例查询.md','查询记录'),('复核/README.md','复核说明')])+'</p>'
body={'home':home,'design':md('01_本体设计.md','design'),'why':md('02_设计依据与文件对照.md','why'),'queries':md('附表/实例查询.md','queries'),'dict':tablepage('本体词典.csv','dict','本体词典','1 恰一，? 最多一，+ 至少一，* 可选多项。文件编号可点击。'),'mapping':tablepage('历史三表字段映射.csv','mapping','历史三表逐列映射','02 工况表，03 案例表，04 关联表。派生项保留计算口径。'),'files':tablepage('文件索引.csv','files','文件索引','点击文件名查看本地原件。01–47 来自 information，M 表示加工溯源，L 表示方法参考。')}
panels=''.join('<article id="'+k+'">'+body[k]+'</article>' for k,l in items)
html="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>秦淮河 · 一站两闸调度知识图谱本体</title><style>
*{box-sizing:border-box}body{margin:0;color:#1c3845;font:16px/1.8 "Microsoft YaHei","PingFang SC",sans-serif;background:#fff}header{background:#123248;position:sticky;top:0;z-index:3}nav,main{max-width:1180px;margin:auto;padding:0 32px}nav{display:flex;align-items:center;gap:9px;white-space:nowrap;overflow:auto;height:66px}a{color:#006657;text-decoration:underline;text-underline-offset:4px}nav a{color:#eaf0f3;padding:7px 14px;text-decoration:none;font-size:15px;border-bottom:2px solid transparent}nav a.sel{background:#224b60;border-color:#77d6bf}nav b{color:#a0e5d3;margin-right:auto;font-weight:600;letter-spacing:.1em}main{padding-bottom:64px}article{margin-top:35px}article[hidden]{display:none}h1,h2,h3{line-height:1.5;color:#112f45;letter-spacing:.01em}h1{font-size:clamp(24px,3vw,33px);margin:8px 0 14px}h2{font-size:23px;border-top:1px solid #d3e0e4;margin:38px 0 16px;padding-top:24px}h3{font-size:19px;margin:26px 0 10px}p{margin:10px 0 17px}.eyebrow,.caption,small{color:#526f79;font-size:14px}.eyebrow{font-weight:bold;color:#006657;letter-spacing:.08em;margin-bottom:0}.wrap,.scroll,pre{overflow:auto}.scroll svg{width:100%;min-width:820px;display:block}.scroll svg a:hover rect{stroke-width:2.7}pre{background:#f3f7f8;border-left:3px solid #528891;padding:16px;line-height:1.6}code{font-family:Consolas,"Microsoft YaHei",monospace;font-size:14px;color:#155964;overflow-wrap:anywhere}table{border-spacing:0;width:100%;font-size:14px;line-height:1.65;text-align:left}td,th{padding:11px 13px;border-bottom:1px solid #d6e3e6;vertical-align:top;min-width:80px;overflow-wrap:anywhere}th{background:#e1eef1;color:#1d4a5b;white-space:nowrap}td:first-child{font-weight:600}tr:nth-child(even){background:#f6f9fa}#files td:nth-child(2){width:39%}#files td:nth-child(3){width:12%}#dict td:last-child{min-width:170px}#dict td:nth-child(3){min-width:115px}tr:target,tr:hover{background:#fff2d2}tr,.anchor{scroll-margin-top:86px}small{display:block;font-size:12px}input{font:inherit;padding:8px 14px;border:1px solid #b3c7cd;border-radius:5px;width:min(80%,520px)}.filter{display:flex;align-items:center;gap:15px;margin-bottom:18px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;margin:24px 0}.cards a{padding:14px 18px;border:1px solid #d7e4e6;border-radius:6px;text-decoration:none}.cards a:hover{background:#f3fafa}.cards span{display:block;color:#405967;font-size:14px}footer{color:#52717c;font-size:13px;margin-top:42px;border-top:1px solid #d5e1e6;padding-top:12px}@media(max-width:720px){nav,main{padding:0 15px}nav b{display:none}nav a{padding:6px}td{min-width:126px}}@media print{header,.filter{display:none}.scroll svg{min-width:0}tr{break-inside:avoid}article{margin:0}body{font-size:11pt}pre{white-space:pre-wrap}}
svg a{text-decoration:none;cursor:pointer}svg a:hover text{font-weight:700}
</style></head><body><header><nav><b>秦淮河　/　V1.0</b>"""+nav+"""</nav></header><main>"""+panels+"""<footer>第三章 · 本体设计　 /　2026-12-17　 /　用于材料分析与历史回查，未核定现行调度指令。</footer></main>
<script>
const all=q=>Array.from(document.querySelectorAll(q));
function filter(inp){let panel=inp.closest('article'),n=0;for(let row of panel.querySelectorAll('tbody tr')){row.hidden=!row.textContent.toLowerCase().includes(inp.value.trim().toLowerCase());if(!row.hidden)n++}panel.querySelector('output').textContent=n+' 条'}
for(let inp of all('input')) inp.oninput=()=>filter(inp);
function route(){let e=document.getElementById(location.hash.slice(1))||document.querySelector('#home'),tab=e.closest('article')||document.querySelector('#home');for(let a of all('article'))a.hidden=a!=tab;for(let b of all('nav a'))b.classList.toggle('sel',b.hash=='#'+tab.id);if(e.tagName=='TR'){let i=tab.querySelector('input');i.value='';filter(i)}if(e==tab)scrollTo(0,0);else e.scrollIntoView({block:'start'});}
window.onhashchange=route;route()
</script></body></html>"""
save('00_本体阅读页.html',html)
class Verify(HTMLParser):
 def __init__(self):super().__init__();self.ids=set();self.links=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if 'id' in d:assert d['id'] not in self.ids;self.ids.add(d['id'])
  if 'href' in d:self.links.append(unquote(d['href']))
v=Verify();v.feed(html)
for l in v.links:assert (l[1:] in v.ids if l.startswith('#') else (OUT/l).is_file()),l
print('Links OK',len(v.links))
