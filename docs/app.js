const LABEL={CAPITULATION:"Step1 แท่งแดงวอลุ่มพีค",TURN_START:"Step1 กลับตัวต้นรอบ",PAUSE_1:"Step2 พักตัวจังหวะ 1",BREAKOUT_PREP:"Step3 ยกจ่อต้าน/เบรคไฮ",CLEAR_SELLERS:"Step4 เคลียร์เม่า"};
const MK={US:"🇺🇸 สหรัฐ",TH:"🇹🇭 ไทย",HK:"🇭🇰 ฮ่องกง",JP:"🇯🇵 ญี่ปุ่น",KR:"🇰🇷 เกาหลี",SG:"🇸🇬 สิงคโปร์"};
let latest={signals:[],scanned:{},missing:[]},track={items:[],updated:null};
const STRICT=document.body.dataset.mode==="strict";
let tab="signals",sortKey=null,sortDir=-1;

const el=(t,props={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(props)){if(k==="class")e.className=v;else if(k==="text")e.textContent=v;else if(k==="on")for(const[ev,fn]of Object.entries(v))e.addEventListener(ev,fn);else e.setAttribute(k,v)}kids.flat().forEach(c=>e.append(c?.nodeType?c:document.createTextNode(c??"")));return e};
const fmt=(n,d=2)=>n==null?"-":Number(n).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const pct=n=>n==null?"-":(n>=0?"+":"")+n.toFixed(2)+"%";
const badge=(sc,g)=>sc==null?"-":el("span",{class:"badge g"+g,text:sc+" ("+g+")"});
function checksTable(cs){
  if(!cs||!cs.length)return "";
  const t=el("table",{class:"chk"},el("tr",{},...["เกณฑ์","ค่าจริง","ต้องได้","ผล","น้ำหนัก"].map(h=>el("th",{text:h}))));
  cs.forEach(c=>t.append(el("tr",{},el("td",{text:c.n}),el("td",{text:c.v}),el("td",{text:c.need}),el("td",{class:c.ok?"ok":"no",text:c.ok?"✓ ผ่าน":"✗ ไม่ผ่าน"}),el("td",{text:c.w}))));
  return t;
}
const link=s=>el("a",{href:"https://finance.yahoo.com/quote/"+encodeURIComponent(s),target:"_blank",rel:"noopener",text:s});

async function load(){
  try{latest=await (await fetch("data/latest.json?"+Date.now())).json()}catch(e){}
  try{track=await (await fetch("data/tracking.json?"+Date.now())).json()}catch(e){}
  if(STRICT){latest.signals=(latest.signals||[]).filter(s=>!s.grade||s.grade==="A");track.items=(track.items||[]).filter(i=>!i.grade||i.grade==="A")}
  document.getElementById("sub").textContent=`สแกนล่าสุด ${latest.run_date||"-"} | อัปเดตการติดตาม ${track.updated||"-"} | สแกนได้ `+Object.entries(latest.scanned||{}).map(([m,n])=>`${m} ${n}`).join(", ");
  const fm=document.getElementById("fm"),fs=document.getElementById("fs");
  Object.entries(MK).forEach(([k,v])=>fm.append(el("option",{value:k,text:v})));
  Object.entries(LABEL).forEach(([k,v])=>fs.append(el("option",{value:k,text:v})));
  render();
}
function filt(list,getSig){
  const m=fm.value,s=fs.value,q=document.getElementById("q").value.trim().toUpperCase();
  const g=(document.getElementById("fg")||{}).value||"";
  return list.filter(x=>(!m||x.market===m)&&(!s||getSig(x).includes(s))&&(!q||x.symbol.toUpperCase().includes(q))&&(!g||!x.grade||g.includes(x.grade)));
}
function th(label,key,cls=""){return el("th",{class:cls,text:label+(sortKey===key?(sortDir>0?" ▲":" ▼"):""),on:{click:()=>{sortDir=sortKey===key?-sortDir:-1;sortKey=key;render()}}})}
function sorted(list){if(!sortKey)return list;return [...list].sort((a,b)=>{const x=a[sortKey],y=b[sortKey];return (x>y?1:x<y?-1:0)*sortDir})}

function renderStats(items){
  const box=document.getElementById("stats");box.replaceChildren();
  if(!items.length)return;
  const p=items.filter(i=>i.pct!=null);
  if(!p.length)return;
  const win=p.filter(i=>i.pct>0).length,avg=p.reduce((s,i)=>s+i.pct,0)/p.length;
  const med=[...p].map(i=>i.pct).sort((a,b)=>a-b)[Math.floor(p.length/2)];
  const mk=(l,v,c="")=>box.append(el("div",{class:"stat"},el("b",{class:c,text:v}),el("span",{text:l})));
  mk("จำนวนหุ้น",p.length);mk("กำลังบวก",`${win} (${(win/p.length*100).toFixed(0)}%)`);
  mk("เฉลี่ย",pct(avg),avg>=0?"up":"dn");mk("มัธยฐาน",pct(med),med>=0?"up":"dn");
  mk("ยังไม่หลุด Stop อ้างอิง",p.filter(i=>!i.hit_stop).length);
  if(!STRICT)["A","B","C"].forEach(g=>{const q=p.filter(i=>i.grade===g);if(!q.length)return;
    const a=q.reduce((s,i)=>s+i.pct,0)/q.length;mk(`เกรด ${g}: ${q.length} ตัว เฉลี่ย`,pct(a),a>=0?"up":"dn")});
}

function render(){
  document.querySelectorAll(".tab").forEach(b=>b.classList.toggle("on",b.dataset.t===tab));
  const v=document.getElementById("view");v.replaceChildren();
  
  if(tab==="signals"){renderStats([]);return renderSignals(v)}
  const items=filt(track.items.filter(i=>i.status===tab),i=>i.signals.map(s=>s.signal));
  renderStats(items);
  const rows=sorted(items.length?items:[]);
  if(!rows.length){v.append(el("p",{class:"note",text:"ยังไม่มีข้อมูลในหมวดนี้"}));return}
  const t=el("table",{},el("tr",{},th("หุ้น","symbol"),th("ตลาด","market","hide-s"),th("สัญญาณ","signals"),STRICT?null:th("คะแนน","score"),th("วันแรก","first_date"),th("ราคาเข้า","entry_price"),th("ล่าสุด","last_price"),th("% เปลี่ยน","pct"),th("สูงสุด%","max_pct","hide-s"),th("ต่ำสุด%","min_pct","hide-s"),th("วัน","days","hide-s")));
  rows.forEach(i=>{
    const tr=el("tr",{class:"row",on:{click:()=>toggle(tr,i)}},
      el("td",{},el("b",{},link(i.symbol))),el("td",{class:"hide-s",text:MK[i.market]||i.market}),
      el("td",{},[...new Set(i.signals.map(s=>s.signal))].map(s=>el("span",{class:"tag",text:LABEL[s]||s}))),
      STRICT?null:el("td",{},badge(i.score,i.grade)),el("td",{text:i.first_date}),el("td",{text:fmt(i.entry_price)}),el("td",{text:fmt(i.last_price)}),
      el("td",{class:i.pct>=0?"up":"dn",text:pct(i.pct)}),el("td",{class:"hide-s up",text:pct(i.max_pct)}),el("td",{class:"hide-s dn",text:pct(i.min_pct)}),el("td",{class:"hide-s",text:i.days??"-"}));
    t.append(tr);
  });
  v.append(t);
  v.append(el("p",{class:"note",text:"คลิกที่แถวเพื่อดูกราฟราคาปิดย้อนหลังนับจากวันแรกที่เข้าเงื่อนไข"}));
}
function toggle(tr,i){
  const nx=tr.nextElementSibling;
  if(nx&&nx.classList.contains("detail")){nx.remove();return}
  document.querySelectorAll(".detail").forEach(d=>d.remove());
  const box=el("div",{class:"chartbox"});
  const sigs=i.signals.map(s=>`${s.date}: ${LABEL[s.signal]||s.signal}`).join(" | ");
  const d=el("tr",{class:"detail"},el("td",{colspan:11},
    el("div",{class:"note",text:`สัญญาณ: ${sigs} | Stop อ้างอิง ${fmt(i.stop)}${i.risk_pct!=null?" (ห่าง "+i.risk_pct+"%)":""} | ครบติดตาม ${i.expire_date} | ราคาล่าสุด ${fmt(i.last_price)} (${i.last_date})`}),
    !STRICT&&i.checks&&i.checks.length?el("div",{},el("div",{class:"note",text:"เกณฑ์ ณ วันแรกที่เข้าเงื่อนไข (ค่าจริงเทียบเกณฑ์)"}),checksTable(i.checks)):"",box));
  tr.after(d);
  drawChart(box,i);
}
const NS="http://www.w3.org/2000/svg";
function svg(t,a={}){const e=document.createElementNS(NS,t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);return e}
function drawChart(box,i){
  const H=i.history;if(!H.length){box.textContent="ยังไม่มีข้อมูลราคา";return}
  const W=900,HT=260,L=56,R=12,T=14,B=28;
  const ys=H.map(h=>h[1]).concat([i.entry_price]);if(i.stop)ys.push(i.stop);
  let lo=Math.min(...ys),hi=Math.max(...ys);const pad=(hi-lo||hi*0.02)*0.08;lo-=pad;hi+=pad;
  const X=k=>L+(H.length===1?(W-L-R)/2:k*(W-L-R)/(H.length-1)),Y=v=>T+(hi-v)*(HT-T-B)/(hi-lo);
  const s=svg("svg",{viewBox:`0 0 ${W} ${HT}`,width:"100%",height:"100%",preserveAspectRatio:"none"});
  for(let g=0;g<=4;g++){const v=lo+(hi-lo)*g/4,y=Y(v);
    s.append(svg("line",{x1:L,x2:W-R,y1:y,y2:y,stroke:"#e3e6ea"}));
    const t=svg("text",{x:L-6,y:y+4,"text-anchor":"end","font-size":13,fill:"#6b7280"});t.textContent=fmt(v);s.append(t)}
  const hl=(v,c,lab)=>{if(v==null)return;const y=Y(v);s.append(svg("line",{x1:L,x2:W-R,y1:y,y2:y,stroke:c,"stroke-dasharray":"6 4"}));
    const t=svg("text",{x:W-R-4,y:y-4,"text-anchor":"end","font-size":13,fill:c});t.textContent=lab;s.append(t)};
  hl(i.entry_price,"#7b8794","ราคาเข้า "+fmt(i.entry_price));hl(i.stop,"#c8382f","Stop อ้างอิง "+fmt(i.stop));
  s.append(svg("polyline",{points:H.map((h,k)=>`${X(k)},${Y(h[1])}`).join(" "),fill:"none",stroke:"#1f5fbf","stroke-width":2.2,"vector-effect":"non-scaling-stroke"}));
  H.forEach((h,k)=>{if(H.length<=60)s.append(svg("circle",{cx:X(k),cy:Y(h[1]),r:2.4,fill:"#1f5fbf"}))});
  [0,H.length-1].forEach((k,n)=>{const t=svg("text",{x:X(k),y:HT-8,"text-anchor":n?"end":"start","font-size":13,fill:"#6b7280"});t.textContent=H[k][0];s.append(t)});
  const tip=el("div",{class:"note",text:"เลื่อนเมาส์บนกราฟเพื่อดูราคาแต่ละวัน"});
  s.addEventListener("mousemove",e=>{const r=s.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*W;
    const k=Math.max(0,Math.min(H.length-1,Math.round((x-L)/((W-L-R)/Math.max(1,H.length-1)))));
    tip.textContent=`${H[k][0]}  ราคาปิด ${fmt(H[k][1])}  (${pct((H[k][1]/i.entry_price-1)*100)} จากราคาเข้า)`});
  box.append(s);box.after(tip);
}
function renderSignals(v){
  const rows=filt(latest.signals||[],s=>[s.signal]);
  if(!rows.length){v.append(el("p",{class:"note",text:"วันนี้ไม่มีสัญญาณตามตัวกรองที่เลือก"}));return}
  const heads=STRICT?["หุ้น","ตลาด","สัญญาณ","วันที่","ราคาปิด","วอลุ่ม(เท่า)","โซน","Stop อ้างอิง","หมายเหตุ"]
                    :["หุ้น","ตลาด","สัญญาณ","คะแนน","วันที่","ราคาปิด","วอลุ่ม(เท่า)","โซน","Stop อ้างอิง","Stop ห่าง"].concat(HASP?["โอกาสชนะ (เรียนรู้)"]:[]);
  const HASP=(latest.signals||[]).some(s=>s.p_win!=null);
  const t=el("table",{},el("tr",{},...heads.map(h=>el("th",{text:h}))));
  const order=STRICT?(a,b)=>a.market.localeCompare(b.market)||b.vol_ratio-a.vol_ratio
                    :(a,b)=>(b.score||0)-(a.score||0)||a.market.localeCompare(b.market)||b.vol_ratio-a.vol_ratio;
  [...rows].sort(order).forEach(s=>{
    const name=el("td",{},el("b",{},link(s.symbol)),s.new?el("span",{class:"tag new",text:"ใหม่"}):"");
    const tag=el("td",{},el("span",{class:"tag",text:LABEL[s.signal]||s.signal}));
    if(STRICT){
      t.append(el("tr",{},name,el("td",{text:MK[s.market]||s.market}),tag,el("td",{text:s.date}),el("td",{text:fmt(s.close)}),el("td",{text:fmt(s.vol_ratio,1)}),el("td",{text:s.zone}),el("td",{text:fmt(s.stop)}),el("td",{class:"note",text:s.note})));
      return;
    }
    const tr=el("tr",{class:"row",on:{click:()=>toggleSig(tr,s)}},name,el("td",{text:MK[s.market]||s.market}),tag,el("td",{},badge(s.score,s.grade)),el("td",{text:s.date}),el("td",{text:fmt(s.close)}),el("td",{text:fmt(s.vol_ratio,1)}),el("td",{text:s.zone}),el("td",{text:fmt(s.stop)}),el("td",{text:s.risk_pct==null?"-":s.risk_pct+"%"}),HASP?el("td",{text:s.p_win==null?"-":s.p_win+"%"}):null);
    t.append(tr);
  });
  v.append(t);
  if(!STRICT)v.append(el("p",{class:"note",text:"คะแนน = สัดส่วนเกณฑ์ที่ผ่าน (ถ่วงน้ำหนัก) เกรด A ผ่านครบทุกข้อ, B ≥85, C ≥70 | คลิกที่แถวเพื่อดูค่าจริงเทียบเกณฑ์ทีละข้อ"}));
  if((latest.missing||[]).length)v.append(el("p",{class:"note",text:`ดึงราคาไม่ได้ ${latest.missing.length} รายการ: ${latest.missing.slice(0,40).join(", ")}${latest.missing.length>40?" ...":""}`}));
}
function toggleSig(tr,s){
  const nx=tr.nextElementSibling;
  if(nx&&nx.classList.contains("detail")){nx.remove();return}
  document.querySelectorAll(".detail").forEach(d=>d.remove());
  tr.after(el("tr",{class:"detail"},el("td",{colspan:11},el("div",{class:"note",text:s.note}),s.p_win!=null?el("div",{class:"note",text:`เรียนรู้จากผลจริง: โอกาสชนะ ${s.p_win}% (เฉลี่ยของสัญญาณนี้ ${s.p_base}%, ตัวอย่าง ${s.learn_n})`}):"",checksTable(s.checks))));
}
document.querySelectorAll(".tab").forEach(b=>b.addEventListener("click",()=>{tab=b.dataset.t;sortKey=null;render()}));
["fm","fs","fg"].forEach(id=>{const e=document.getElementById(id);if(e)e.addEventListener("change",render)});
document.getElementById("q").addEventListener("input",render);
load();
