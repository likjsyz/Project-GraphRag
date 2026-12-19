"use strict";
// 只处理界面列出的六类问题。图上按关系遍历，实测记录按时间键展开。
const $ = id => document.getElementById(id);
const data = JSON.parse($("dataset").textContent);
$("dataset").remove();
const {nodes, edges} = data.graph;
const byId = new Map(nodes.map(n=>[n.id,n]));
const byTime = new Map(data.rows.map(r=>[r[0],r]));
const ofType = t => nodes.filter(n=>n.type===t);
const num = x=>x.toLocaleString("zh-CN");
const fmt = x => x===null?"缺测":x.toFixed(2);
const sign = x => (x>0?"+":"")+x.toFixed(2);
const esc = v=>String(v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
const date = k=>String(k).replace(/^(\d{4})(\d\d)(\d\d)(\d\d)$/,"$1-$2-$3 $4:00");
const chain = (...xs)=>'<div class="chain">'+xs.map(x=>'<b>'+esc(x)+'</b>').join('<i>→</i>')+'</div>';
const lead = x=>'<div class="lead">'+esc(x)+'</div>';
const warn = x=>'<div class="caution">'+esc(x)+'</div>';
const small = x=>'<small>'+esc(x)+'</small>';
const details = (label,html)=>'<details><summary>'+esc(label)+'</summary>'+html+'</details>';
const table = (head,body)=>'<div class="tabs"><table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join("")+
  '</tr></thead><tbody>'+body.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
const fmtRef = ref=>ref ? data.paths[ref[0]]+' · 第 '+ref[1]+' 行' : '缺少记录';
const cite = r=>data.batches[r[1]-1]+'.jsonl · 第 '+r[2]+' 行';
const refLabel = (p)=>[p.path,p.locator].filter(Boolean).join(' · ');
const direct = (id,pred)=>edges.filter(e=>e.source===id && e.predicate===pred).map(e=>e.target);
let picked, added, mode=0;
function use(id){
  const n=byId.get(id);
  if(!n)throw Error("缺少节点 "+id);
  picked.set(id,n);return n;
}
const via = (id,pred)=>{use(id);return direct(id,pred).map(use)};
function local(id,type,label,properties){
  picked.set(id,{id,type,label,properties});
}
function link(source,predicate,target){
  added.push({source,predicate,target,properties:{}});
}
// 数组解码规则与 build.make_index 一致。只在返回的场景上展开观测。
function expand(r){
  const id='h_'+r[0];
  if(picked.get(id)?.properties.batch)return;
  local(id,'历史场景',date(r[0]),{key:r[0],batch:r[1],scene_id:'QHH-'+String(r[0]).slice(0,8)+'-'+String(r[0]).slice(8)+'0000',locator:cite(r)});
  function observe(postfix, station, props){
    const obj=use(station),oid=id+'_'+postfix;
    local(oid,'观测记录',obj.label+' · '+date(r[0]),props);
    link(id,'关联观测',oid);link(oid,'监测对象',station);
    via(station,'站点资料来源');
    return oid;
  }
  observe('east','east',{level_m:r[3],change_3h_m:r[4],source:fmtRef(r[13][0]),baseline_source:fmtRef(r[13][1])});
  for (const [i,key] of ['wuding','newriver'].entries()){
    const station=via(key,'样例采用测站')[0].id;
    const work=r[11+i];
    const obs=observe(key,station,{up_m:r[5+2*i],down_m:r[6+2*i],flow_raw:r[9+i],flow_quality:r[17][i],
       source:fmtRef(r[13][2+i]),flow_source:fmtRef(r[14][i])});
    if(work){
      local(obs+'_work','工情快照',use(key).label+' · 工情',{lag_seconds:work[0],code_verified:!!work[1],
        holes:work[2].map(([state,height,file,line],j)=>({hole:j+1,state,height_raw:height,source:fmtRef([file,line])}))});
      link(obs,'配对工情',obs+'_work');
    }
  }
  for(const [i,station,field,file] of [[15,'east','DRP','雨情'],[16,'s_60116200','TDZ','潮位水情']]){
    const v=r[i];
    if(v)observe(field,station,{field,value_raw:v[0],source:'data/秦淮河相关数据/站点+水雨情/'+file+'.csv · 第 '+v[1]+' 行',extra:v[2]});
  }
}
function waterRefs(r){
  return small(cite(r))+small('东山 · '+fmtRef(r[13][0])+'，3 小时前 · '+fmtRef(r[13][1]))+
    small('武定门 · '+fmtRef(r[13][2]))+small('秦淮新河 · '+fmtRef(r[13][3]));
}
function lookup(k){
  const r=byTime.get(k);
  if(r)return r;
  const iso=data.isolated.find(v=>v['参考时刻'].slice(0,16)===date(k));
  if(iso)throw new RangeError(date(k)+' 的'+iso['字段']+'原值为 '+iso['原值']+'，已隔离待核。'+iso['来源'].file+' · '+iso['来源'].sheet+' 第 '+iso['来源'].line+' 行。');
  throw new RangeError(date(k)+' 没有入选场景，不能补成零值或擅自替换时间。可试 2024-07-02 08:00。');
}
function doc(n){
  const p=n.properties;
  return '<blockquote>'+esc(p.excerpt)+'</blockquote>'+small(refLabel(p));
}
function ruleQA(k,rid){
  const rule=use(rid), p=rule.properties;
  const src=via(rid,'规则原文来源')[0],scope=via(rid,'适用范围来源')[0];
  const conds=via(rid,'包含触发条件'), acts=via(rid,'规定动作');
  const r=lookup(k);expand(r);
  const tests=conds.map(c=>{
    const a=c.properties;
    const locs=via(c.id,'监测对象');
    if(a.operator==='>' && Number.isFinite(a.threshold_m) && locs.some(n=>n.id==='east')){
      const hit=r[3]>a.threshold_m;
      const cid='check_'+k;
      local(cid,'数值核验',date(k)+' · '+(hit?'满足':'不满足'),{comparison:a.operator,threshold_m:a.threshold_m,level_m:r[3],hit,scope:'仅对照数值'});
      link(cid,'核验条件',c.id);link(cid,'依据观测','h_'+k+'_east');
      return [a.text,'东山 '+fmt(r[3])+' m',hit?'满足':'不满足'];
    }
    const gap={'水位趋势':'3 小时净变化 '+sign(r[4])+' m，持续上涨口径待核','预报降雨量级':'缺当时发布的降雨预报，观测雨量不能替代',
      '长江潮位与内河水位':'缺适用断面和基面核对','引水要求':'缺当时的引水需求记录','长江潮位':'缺指定参考站和判别标准','两闸自排':'缺自排能力判定依据'};
    return [a.text,gap[a.metric]||'未取得对应证据','未知'];
  });
  const priority=acts.flatMap(n=>via(n.id,'规则要求优先于').map(m=>[n,m]));
  let out=lead(tests[0][2]==='未知'?'现有证据不足以判定该分支。':
    '东山水位 '+fmt(r[3])+' m，'+(tests[0][2]==='满足'?'超过':'未超过')+fmt(conds[0].properties.threshold_m)+' m。');
  out+=chain('2022 年预案',rule.label,'条件'+(conds.length>1?'（同时满足）':''),'时刻观测','核验结果');
  out+=table(['条文条件','检索证据或缺口','判定'],tests);
  if(rid==='r_flood'){
    const next=byTime.get(hourKey(k,1));
    if(next) {
      expand(next);
      const c=conds[0].properties;
      out+='<p>下一整点 '+esc(date(next[0]))+' 的东山水位为 '+fmt(next[3])+' m，'+
          (next[3]>c.threshold_m?'超过阈值':next[3]===c.threshold_m?'等于阈值，不满足严格大于条件':'低于阈值')+'。</p>';
      out+=small('下一整点 · '+fmtRef(next[13][0]));
    }
  }
  out+=warn((+String(k).slice(0,4)!==p.year?'跨年度回放。':'')+'仅核对条件，适用工况和正式指令需另查。不能据此认定当时已操作。');
  out+='<h3>条文中提到哪些工程？</h3>'+table(['作用对象','限定词','规则动作'],acts.map(a=>[
    via(a.id,'作用对象')[0].label,a.properties.qualifier,a.properties.action]));
  if(priority.length)out+=small('条文顺序 · '+priority.map(([a,b])=>direct(a.id,'作用对象').map(x=>use(x).label)+' 优先于 '+direct(b.id,'作用对象').map(x=>use(x).label)).join('、'));
  return out+'<h3>原文与记录</h3>'+doc(src)+doc(scope)+waterRefs(r);
}
function hourKey(k,offset){
  // 时间只作原表时间的日历算术，不改变时区。
  const t=Date.parse(date(k).replace(' ','T')+':00Z');
  return +new Date(t+3600000*offset).toISOString().slice(0,13).replace(/\D/g,'');
}
function oneScene(k){
  const r=lookup(k);expand(r);
  const work=[r[11],r[12]];
  let out=lead('东山 '+fmt(r[3])+' m，过去 3 小时'+(r[4]===0?'持平。':(r[4]>0?'上涨 ':'下降 ')+fmt(Math.abs(r[4]))+' m。'));
  out+=chain('测站','时间 '+date(k),'水情与工情','原始行号');
  out+=table(['工程','闸上 / m','闸下 / m','上减下 / m','流量原值','工情快照'],work.map((w,i)=>[
    i?'秦淮新河闸':'武定门闸',fmt(r[5+i*2]),fmt(r[6+i*2]),sign(r[5+i*2]-r[6+i*2]),r[9+i]??r[17][i]??'缺测',
    !w?'未配齐':w[0]?'早 '+w[0]+' 秒':'同刻']));
  out+=small('流量和开高保留原值，单位待核。状态码不推断为实际开孔数，缺测与数值 0 分开显示。');
  for(const [i,w] of work.entries()){
    if(!w)continue;
    out+=details((i?'秦淮新河闸':'武定门闸')+' · '+w[2].length+' 孔记录'+(w[1]?' · 有字段说明':' · 码表待核'),
      table(['孔号','状态码','开高原值','来源'],w[2].map(([s,h,f,l],j)=>[j+1,s,h,fmtRef([f,l])])));
  }
  out+='<h3>同一整点的外围观测</h3>'+table(['站名和站码','观测字段','原值','来源'],[15,16].map((i)=>{
    const v=r[i];return [i===15?'东山 62702350':'南京 60116200',i===15?'雨情 DRP':'潮位 TDZ',v?(v[0]??v[2]):'未匹配',v?(i===15?'雨情':'潮位水情')+'.csv 第 '+v[1]+' 行':'—'];
  }))+small('只按站码和时间匹配。观测雨量不代表预报，南京站潮位不代替两闸闸下水位。');
  out+='<h3>记录出处</h3>'+waterRefs(r);
  return out+small('流量 · 武定门 '+fmtRef(r[14][0])+' / 秦淮新河 '+fmtRef(r[14][1]));
}
function comparison(a,b){
  const rows=[lookup(a),lookup(b)];rows.forEach(expand);
  const delta=rows[1][3]-rows[0][3];
  return lead('东山水位'+(Math.abs(delta)<1e-8?'相同。':'相差 '+fmt(Math.abs(delta))+' m。')+'两时刻的观测差异如下。')+
    chain('两个场景','站码对齐','同指标对照')+
    table(['指标',date(a),date(b)],[
      ['东山水位 / m',...rows.map(r=>fmt(r[3]))],['3 小时涨幅 / m',...rows.map(r=>sign(r[4]))],
      ...['武定门','秦淮新河'].flatMap((g,i)=>[
        [g+'水位差 / m',...rows.map(r=>sign(r[5+i*2]-r[6+i*2]))],
        [g+'流量原值',...rows.map(r=>r[9+i]??'缺测')],[g+'工情滞后 / 秒',...rows.map(r=>r[11+i]?.[0]??'未配齐')]])])+
    small('水位差为闸上减闸下。流量口径待核，仅对比记录，不作因果推断。')+
    rows.map(r=>'<h3>'+date(r[0])+'</h3>'+waterRefs(r)+small('流量 · '+r[14].map(fmtRef).join(' / '))).join('');
}
function consult(term){
  function record(n){
    const p=use(n.id).properties;
    via(n.id,'摘自');via(n.id,'涉及工程');
    return '<div class="record"><span class="flag">'+esc(p.category||'待核片段')+'</span>'+esc(p.time?.slice(11,16)||'阶段 '+p.phase)+
      '　'+esc(p.summary||p.review)+(p.action_time?small('报告中所述调整时间 · '+p.action_time):'')+
      (p.summary?details("查看过程图原文",doc(n)):doc(n))+'</div>';
  }
  if(term){
    const found=nodes.filter(n=>['会商记录','调度片段'].includes(n.type) &&
      [n.properties.excerpt,...n.properties.keywords,n.properties.summary||''].some(x=>x.includes(term)));
    return lead('找到 '+found.length+' 条相关记录和候选片段。')+small("按过程图和文字位置排列。清空检索词可返回会商时间线。")+found.map(record).join('');
  }
  const items=[];
  let current=use('evt_2_008');
  while(current && !items.includes(current)){
    items.push(current);current=via(current.id,'下一条会商记录')[0];
  }
  const n=items.find(n=>n.properties.category==='建议');
  const feedback=via(n.id,'后续反馈')[0];
  const a=lookup(via(n.id,'同小时前一整点')[0].properties.key);
  const b=lookup(via(n.id,'后一整点')[0].properties.key);
  expand(a);expand(b);
  const reports=via(items.find(v=>v.properties.category==='通知').id,'后续相关报告');
  return lead('05:00 至 06:00，东山水位从 '+fmt(a[3])+' m 变为 '+fmt(b[3])+' m，变化 '+sign(b[3]-a[3])+' m。')+
    chain('整点观测','同小时会商','建议','反馈','后续报告')+
    '<p>'+esc(n.properties.summary)+'。'+esc(feedback.properties.summary)+'。</p>'+
    table(['会商中报告的工程','消息时间','报告所述调整时间','原文序号'],reports.map(v=>[via(v.id,'涉及工程')[0].label,v.properties.time.slice(11,16),v.properties.action_time.slice(11),v.properties.locator]))+
    warn('过程图中的建议不等于执行。后续报告只能说明报告所述内容，不能据此把水位变化归因于某项操作。')+
    '<h3>前后两次观测</h3>'+[a,b].map(r=>small(date(r[0])+' · '+cite(r)+' · '+fmtRef(r[13][0]))).join('')+
    '<h3>2023 年 7 月 17 日 · 按消息时间排列</h3>'+items.map(record).join('');
}
function station(term){
  const query=term.trim();
  const match=ofType('站点').filter(n=>[n.label,n.properties.source_name,n.properties.code].some(s=>s.includes(query)));
  const gates=ofType('工程').filter(n=>[n.label,...n.properties.aliases,...(n.id==='newriver'?['秦淮新河水利枢纽']:[])].some(s=>s.includes(query))
    ||direct(n.id,'样例采用测站').some(id=>match.some(n=>n.id===id)));
  for(const g of gates) for(const s of via(g.id,'样例采用测站'))if(!match.includes(s))match.push(s);
  for(const s of match)via(s.id,'站点资料来源');
  const rows=match.map(n=>[n.label,n.properties.code,n.properties.river||'未填',n.properties.datum||'未填',n.properties.line]);
  let out=lead('检索到 '+match.length+' 条站点记录、'+gates.length+' 个已建模工程。')+
    chain('工程或站名','站码','站点原表')+
    (match.length?table(['站点','站码','河流','基面','站点.csv 行号'],rows):'');
  if(match.some(s=>s.properties.code==='62702450'))out+=warn('同名测站保留独立站码。历史场景沿用水情和工情资料中的 62702451，未并入 62702450。');
  for(const g of gates){
    const station=via(g.id,'样例采用测站')[0],source=via(g.id,'工程资料来源')[0];
    out+='<h3>'+esc(g.label)+' · 样例关联站码 '+esc(station.properties.code)+'</h3>';
    const attr=via(g.id,'具有属性')[0];
    if(attr){
      use('hub');
      out+='<p>据 '+esc(attr.properties.as_of)+' 资料，节制闸设 '+attr.properties.holes+' 孔，设计排洪流量 '+attr.properties.design_flow_m3s+' m³/s。设计值不代表某时刻的实际流量。</p>';
    }
    out+=doc(source);
  }
  return out+small('资料 · data/秦淮河相关数据/站点+水雨情/站点.csv');
}
function similar(k){
  const r=lookup(k);expand(r);
  const before=hourKey(k,-24);
  const vars=t=>[t[3],t[4],t[5]-t[6],t[7]-t[8]];
  const q=vars(r),sums=[0,0,0,0],squares=[0,0,0,0];
  let count=0;
  for(const t of data.rows){
    if(t[0]>=before)break;
    vars(t).forEach((v,i)=>{sums[i]+=v;squares[i]+=v*v});count++;
  }
  if(count<2)return warn('缺少早于该时刻 24 小时以上的候选样本。');
  const sd=squares.map((s,i)=>Math.sqrt(Math.max(0,s/count-(sums[i]/count)**2)));
  if(sd.some(s=>s<1e-9))return warn("可用历史样本变异不足，不能计算四维标准化距离。");
  const best=new Map();
  for(const t of data.rows){
    if(t[0]>=before)break;
    const distance=Math.hypot(...vars(t).map((v,i)=>(v-q[i])/sd[i]));
    const day=Math.floor(t[0]/100);
    if(!best.has(day)||best.get(day).distance>distance)best.set(day,{t,distance});
  }
  const near=Array.from(best.values()).sort((a,b)=>a.distance-b.distance).slice(0,3);
  const rows=[[date(k),...q.map(fmt),'查询']];
  for(const {t,distance} of near){
    expand(t);added.push({source:'h_'+k,predicate:'本次检索水情相近',target:'h_'+t[0],properties:{distance,method:'历史池标准化欧氏距离',sd,count}});
    rows.push([date(t[0]),...vars(t).map(fmt),distance.toFixed(3)]);
  }
  return lead('从更早的 '+num(count)+' 条记录里，按日期去重后返回 '+near.length+' 个时刻。')+
    chain('查询时刻','四项水情特征','更早的历史日期','原始行号')+
    table(['时刻','东山水位','3 小时涨幅','武定门水位差','新河水位差','距离'],rows)+
    small('水位单位为 m。仅使用早于查询时刻 24 小时以上的记录估计各项标准差。距离越小，水情越接近。每个自然日仅保留最近的一个时刻。')+
    warn('不同日期仍可能属于同一洪水过程。相似度不包含调令、流量或事后结果，不能据此推断适合采用相同操作。')+
    [r,...near.map(v=>v.t)].map(t=>details(date(t[0])+' · 第 0'+t[1]+' 批',waterRefs(t))).join('');
}
const modes=[
  ['规则核验','东山水位是否满足预案里的条件？','对照 2022 年预案的 5 个分支。切换条文可查看缺少哪些证据。',2022062413],
  ['历史观测','这一时刻，两闸水情和工情如何？','按整点查询。可展开逐孔记录，核对观测时间和来源。',2024070208],
  ['时刻对比','两个时刻的水情有哪些不同？','对比东山站涨幅、两闸水位差、流量和工情时间偏差。',2024070208,2024071408],
  ['会商与原文','2023 年 7 月 17 日 5 至 6 时，水位和会商有何记录？','留空查看已标注的会商过程。输入关键词检索四份过程图。'],
  ['相似水情','过去哪些时刻的水情最接近？','只比较东山水位、3 小时涨幅和两闸水位差。',2024070208],
  ['工程与站点','同名测站怎样区分？工程资料记载了什么？','可输入工程名、站名或站码。清空可查看全部站点。']
];
const dateField=(name,label,k)=>'<label>'+label+'<input type="datetime-local" name="'+name+'" value="'+date(k).replace(" ","T")+'" step="3600" required></label>';
let lastQuery='';
function choose(i,params=null){
  mode=i;
  lastQuery=params?.query||'';
  $("utterance").value=lastQuery;
  $("message").textContent=lastQuery?'识别为「'+modes[i][0]+'」。下方列出实际检索条件。':'可用完整日期和整点时间提问，也可直接选择问题类型。';
  $("question").parentElement.hidden=false;
  const [label,title,hint,a,b]=modes[i];
  Array.from($("modes").children).forEach((btn,j)=>btn.setAttribute('aria-pressed',String(i===j)));
  $("topic").textContent=label;
  $("question").textContent=title;
  $("explain").textContent=hint;
  let form=a?dateField('a',b?'时刻 A':'查询整点',a):'';
  if(b)form+=dateField('b','时刻 B',b);
  if(i===0)form+='<label>条文分支<select name="rule">'+ofType('调度规则').map(n=>'<option value="'+n.id+'">'+esc(n.label)+'</option>').join('')+'</select></label>';
  if(!a)form+='<label class="textquery">'+(i===3?'过程图关键词':'工程或测站')+'<input name="term" type="search" maxlength="80" placeholder="'+(i===3?'例如 降雨、武定门、流量':'例如 秦淮新河、62702451')+'" value="'+(i===5?'武定门闸':'')+'"></label>';
  $("form").innerHTML=form+'<button type="submit" class="go">检索证据</button>';
  if(params)for(const [key,val] of Object.entries(params))if(key!=='query')$("form").elements.namedItem(key).value=val;
  run();
}
function run(){
  picked=new Map();added=[];
  const f=new FormData($("form"));
  const key=name=>Number(String(f.get(name)||'').replace(/\D/g,'').slice(0,10));
  const a=key('a'),b=key('b'),term=(f.get('term')||'').trim();
  $("question").textContent=mode===3&&term?'四份调度过程图里，哪些片段提到了“'+term+'”？':modes[mode][1];
  try{
    const retrieve=[()=>ruleQA(a,f.get('rule')),()=>oneScene(a),()=>comparison(a,b),()=>consult(term),()=>similar(a),()=>station(term)];
    $("result").innerHTML=retrieve[mode]();
  }catch(err){
    if(!(err instanceof RangeError))throw err;
    picked.clear();added=[];$("result").innerHTML=warn(err.message);
  }
  $("save").hidden=!picked.size;
}
$("form").onsubmit=e=>{e.preventDefault();run()};
$("form").oninput=()=>{
  lastQuery='';$("utterance").value='';$("message").textContent='正在使用下方的结构化查询条件。';
  $("save").hidden=true;$("result").innerHTML=small('查询条件已变更，请点击检索证据。')
};
// 受限语法。缺时间、概念不匹配、预报缺失等情况不能套用示例默认时间。
function parseQuestion(query){
  const q=query.normalize("NFKC").trim();
  const fail=msg=>{throw new RangeError(msg)};
  const prefix=q.match(/^(?:查找|搜索|检索|查询)?(?:会商原文|过程图|调度片段)[：:\s]*(.+)$/);
  if(prefix)return [3,{query,term:prefix[1].trim()}];
  if(/应该|应当|建议怎么|如何调度|怎么办|如何操作|怎么开|该开|开几孔|实时|现在|明天|预测|预计|未来/.test(q))
    fail('仅支持历史证据查询。没有实时工况、已核实的预报或审批资料，不能生成现场操作建议或预测。');
  if(/为何|为什么|导致|造成|因果|效果如何/.test(q))fail('当前只支持观测对照和原文检索。判断原因还需要其他证据。');
  if(/赤山|水库|泵站|抽水站|固城湖|三峡|船闸|流速|库容|泄洪量|发电/.test(q))
    fail('当前问答只关联东山与两闸及选定的外围观测。其他对象可在“工程与站点”或“会商与原文”中按关键词检索。');
  if(/会商|反馈|执行|调度过程|通知/.test(q)){
    const dateFound=q.match(/20\d\d[年./-]\d{1,2}[月./-]\d{1,2}/g)||[];
    if(dateFound.length!==1||!/^2023[年./-]0?7[月./-]17$/.test(dateFound[0]))
      fail('联查会商与观测目前标注了 2023 年 7 月 17 日 05:00 至 06:00。其他时间可用“过程图：关键词”检索原文。');
    const hours=Array.from(q.matchAll(/(\d{1,2})(?:时|点|:)(\d{1,2})?/g));
    if(hours.some(m=>Number(m[1])!==5&&!(Number(m[1])===6&&!Number(m[2]))))
      fail('当前会商回放范围为当天 05:00 至 06:00。');
    return [3,{query,term:''}];
  }
  const dates=Array.from(q.matchAll(/(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})(?:日|号|T|\s)+\s*(\d{1,2})(?:时|点|:)(\d{1,2})?(?::(\d\d))?/g));
  const times=dates.map(m=>{
    if(Number(m[5]||0)||Number(m[6]||0)||m[0].endsWith(':'))
      fail('水情索引使用完整整点，请给出整点。不会自动取整。');
    const k=+([m[1],...m.slice(2,5).map(x=>x.padStart(2,'0'))].join(''));
    if(!byTime.has(k))lookup(k);
    return date(k).replace(' ','T');
  });
  if(!dates.length && !/20\d\d[年./-]/.test(q) && /站码|站点|编码|设计|几孔|简介|哪条河|属于|建成|站名|基面|^\d{8}$/.test(q)){
    const key=q.match(/\d{8}|秦淮新河(?:节制闸|闸|水利枢纽)?|武定门(?:节制闸|闸)?|东山站?|南京站?|新河闸|武闸/);
    if(key)return [5,{query,term:key[0]==='南京站'?'南京':key[0]}];
  }
  if(!times.length)fail('请写出完整日期和整点，例如“2023年6月18日8时两闸工情如何”。也可从问题类型中选择模板。');
  if([...q.matchAll(/((?:19|20)\d\d)\s*年[度的]*预案/g)].some(m=>m[1]!=='2022'))
    fail('样例只收录 2022 年度预案中的五个分支。');
  if(times.length>2||dates.length!==(q.match(/20\d\d[年./-]\s*\d{1,2}[月./-]/g)||[]).length||
     dates.length!==(q.replace(/\d{1,2}:\d\d:\d\d/g,'0时').match(/\d{1,2}(?:时|点|:)/g)||[]).length)
    fail('请分别写出一到两个完整的年月日和整点，不支持时间区间统计。');
  if(/平均|累计|最高|最大|最小|最低|总计|多少次|多少天|多少小时|开了几孔|开了多少|是否开|有无开|闭闸|有没|关闭|哪几个孔/.test(q))
    fail('暂不支持区间汇总或从状态码推断操作，请查对应时刻的观测原值。');
  if(times.length===2 && /比较|相比|对比|不同|区别|差异|变化|相差/.test(q))return [2,{query,a:times[0],b:times[1]}];
  if(times.length!==1)fail('两个整点的查询请包含“对比”或“变化”，规则核验一次选择一个时刻。');
  const a=times[0];
  if(/武定门|秦淮新河|两闸/.test(q)&&/超警|警戒水位|超过\d/.test(q)&&!q.includes('东山'))
    fail('已核验的水位阈值只对应东山站，不能用来判断其他测站是否超警。');
  if(/相似|类似|最像|接近/.test(q))return [4,{query,a}];
  if(/警戒|阈值|超过|规则|条件|预案|倒灌|超警|预降|自排/.test(q)){
    if(/(?:超过|高于|低于|阈值|警戒水位)\s*\d/.test(q)&&!/(?:超过|高于|低于|阈值|警戒水位)\s*8\.80*(?!\d)/.test(q))
      fail('样例只核验预案中的东山 8.8 m 数值条件，不支持任意阈值。');
    const rule=/倒灌/.test(q)?'r_back':/自排/.test(q)?'r_pump':/预降/.test(q)?'r_pre':/暴雨|继续上涨/.test(q)?'r_rising':'r_flood';
    return [0,{query,a,rule}];
  }
  if(/水位|工情|水情|流量|涨幅|降雨|雨量|潮位|开度|状态码|闸上|闸下/.test(q))return [1,{query,a}];
  fail('未识别问题类型。可问某一整点的水情、工情、规则条件或历史相似水情。');
}
$("ask").onsubmit=e=>{
  e.preventDefault();
  try{choose(...parseQuestion($("utterance").value.trim()))}
  catch(err){
    if(!(err instanceof RangeError))throw err;
    $("question").parentElement.hidden=true;
    $("save").hidden=true;$("result").innerHTML=warn(err.message);
    $("message").textContent='未匹配到支持的问法。请补充条件或选择问题类型。';
  }
};
$("save").onclick=()=>{
  const subset={question:$("question").textContent,input:lastQuery,parameters:Object.fromEntries(new FormData($("form"))),
    nodes:[...picked.values()],edges:[...edges.filter(e=>picked.has(e.source)&&picked.has(e.target)),...added]};
  const url=URL.createObjectURL(new Blob([JSON.stringify(subset,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='秦淮河_'+modes[mode][0]+'_证据子图.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
};
$("stats").textContent=num(data.rows.length)+' 个历史时刻　/　'+num(nodes.length)+' 个静态节点';
$("inventory").innerHTML='索引覆盖 '+date(data.rows[0][0]).slice(0,10)+' 至 '+date(data.rows.at(-1)[0]).slice(0,10)+'，时刻不连续。<br>'+ofType("站点").length+' 个站点 · '+ofType("调度规则").length+' 个规则分支<br>'+ofType("会商记录").length+' 条会商记录 · '+ofType("调度片段").length+' 个候选片段';
modes.forEach(([name],i)=>{
  const el=document.createElement("button");el.innerHTML='<span>0'+(i+1)+'</span>'+name;
  el.onclick=()=>choose(i);$("modes").appendChild(el);
});
choose(0);
