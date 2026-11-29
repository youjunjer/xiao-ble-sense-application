from __future__ import annotations

import asyncio
import json
import struct
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from bleak import BleakClient, BleakScanner

DEVICE_NAME = "eric_1030"
UART_SERVICE_UUID = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
UART_TX_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
PACKET_FORMAT = "<Ihhhhhh3sB"
PACKET_SIZE = struct.calcsize(PACKET_FORMAT)
WEB_HOST = "127.0.0.1"
WEB_PORT = 8765
MAX_SAMPLES = 600

state_lock = threading.Lock()
samples: deque[dict[str, float | str | None]] = deque(maxlen=MAX_SAMPLES)
device_states: dict[str, dict[str, object]] = {}
primary_device_address: str | None = None
connection_state = {
    "connected": False,
    "status": "等待啟動 BLE 接收器",
    "device": DEVICE_NAME,
    "last_sample": None,
}
ble_event_loop: asyncio.AbstractEventLoop | None = None
scan_restart_event: asyncio.Event | None = None
MAX_PARALLEL_CONNECTIONS = 3

PAGE = r'''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>XIAO BLE Sense 動作儀表</title>
<style>
:root{color-scheme:light;--ink:#172033;--muted:#667085;--card:#fff;--line:#e5eaf1;--blue:#2563eb;--red:#dc2626;--green:#16a34a}
*{box-sizing:border-box}body{margin:0;background:#f3f6fb;color:var(--ink);font-family:system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1100px;margin:0 auto;padding:28px 20px 40px}header{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px}
h1{font-size:25px;margin:0 0 6px}.sub{color:var(--muted);font-size:14px}.multi-link,.game-link{color:#2563eb;text-decoration:none;font-size:14px;font-weight:600;white-space:nowrap}.header-links{display:flex;gap:16px;align-items:center}.status{padding:9px 13px;border-radius:999px;background:#eef2f7;color:#526070;font-size:14px;white-space:nowrap}.status.on{background:#dcfce7;color:#166534}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:16px}.card,.chart-card{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:0 5px 20px #17203308}
.card{padding:17px 19px}.label{font-size:14px;color:var(--muted);margin-bottom:8px}.value{font-size:29px;font-weight:650;font-variant-numeric:tabular-nums}.unit{font-size:14px;color:var(--muted);margin-left:5px}.card-note{display:block;margin-top:7px;color:var(--muted);font-size:12px}
.activity-animation{display:flex;align-items:center;gap:10px;min-height:56px;padding:6px 11px;border-radius:14px;transition:background-color .3s,color .3s}.activity-animation.rest{background:#eff6ff;color:#2563eb}.activity-animation.light{background:#fff7ed;color:#c2410c}.activity-animation.vigorous{background:#fef2f2;color:#dc2626}.activity-icon{display:inline-block;font-size:35px;line-height:1;transform-origin:50% 85%}.activity-value{font-size:24px;font-weight:700}.activity-animation.rest .activity-icon{animation:rest-breathe 2.2s ease-in-out infinite}.activity-animation.light .activity-icon{animation:walk-sway .75s ease-in-out infinite alternate}.activity-animation.vigorous .activity-icon{animation:run-bounce .32s ease-in-out infinite alternate}@keyframes rest-breathe{0%,100%{transform:translateY(0) scale(1)}50%{transform:translateY(-2px) scale(1.06)}}@keyframes walk-sway{0%{transform:translateY(1px) rotate(-7deg)}100%{transform:translateY(-3px) rotate(7deg)}}@keyframes run-bounce{0%{transform:translateY(2px) rotate(-12deg) scale(.96)}100%{transform:translateY(-5px) rotate(12deg) scale(1.08)}}
.flight-card{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:0 5px 20px #17203308;padding:18px 20px;margin-bottom:16px}.flight-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px}.flight-head h2{font-size:17px;margin:0}.flight-note{font-size:13px;color:var(--muted)}.flight-layout{display:grid;grid-template-columns:minmax(240px,1.1fr) minmax(210px,.9fr);gap:18px;align-items:stretch}
.flight-scene{position:relative;min-height:280px;border-radius:14px;overflow:hidden;display:grid;place-items:center;perspective:700px;background:radial-gradient(ellipse at center,#183a5b 0,#10263d 55%,#0b1829 100%)}.flight-scene:before,.flight-scene:after{content:"";position:absolute;pointer-events:none}.flight-scene:before{inset:0;background-image:linear-gradient(#8fb6d022 1px,transparent 1px),linear-gradient(90deg,#8fb6d022 1px,transparent 1px);background-size:36px 36px;mask-image:linear-gradient(transparent,#000 18%,#000 82%,transparent)}.flight-scene:after{width:72%;height:1px;background:#d7e8f880;left:14%;top:50%;box-shadow:0 0 14px #87d6ff55}
.flight-crosshair{position:absolute;width:42px;height:42px;border:1px solid #d7e8f855;border-radius:50%;z-index:1}.flight-crosshair:before,.flight-crosshair:after{content:"";position:absolute;background:#d7e8f899}.flight-crosshair:before{height:1px;width:64px;left:-12px;top:20px}.flight-crosshair:after{width:1px;height:64px;top:-12px;left:20px}
.aircraft-canvas{position:relative;z-index:2;width:100%;height:280px;display:block}
.attitude-readouts{display:grid;grid-template-columns:1fr 1fr;gap:10px;align-content:center}.attitude-box{background:#f5f8fc;border:1px solid var(--line);border-radius:12px;padding:13px 14px}.attitude-label{font-size:13px;color:var(--muted);margin-bottom:5px}.attitude-value{font-size:23px;font-weight:650;font-variant-numeric:tabular-nums}.attitude-explain{grid-column:1/-1;color:var(--muted);font-size:13px;line-height:1.6;margin:3px 2px 0}
.chart-card{padding:18px 20px}.chart-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px}.chart-head h2{font-size:17px;margin:0}.legend{display:flex;gap:14px;color:var(--muted);font-size:13px}.legend span{display:flex;align-items:center;gap:6px}.dot{width:9px;height:9px;border-radius:50%}
canvas{display:block;width:100%;height:360px}.hint{color:var(--muted);font-size:13px;margin-top:8px}.error{color:#b42318}
@media(prefers-reduced-motion:reduce){.activity-icon{animation:none!important}}
@media(max-width:650px){main{padding:20px 12px}.cards{grid-template-columns:repeat(2,1fr);gap:8px}.card{padding:13px 10px}.value{font-size:22px}.chart-card,.flight-card{padding:14px 10px}.legend{gap:8px;font-size:12px}canvas{height:280px}header{align-items:flex-start;flex-direction:column}.flight-layout{grid-template-columns:1fr}.flight-scene{min-height:240px}.flight-note{display:none}}
</style>
</head>
<body>
<main>
<header><div><h1>XIAO BLE Sense 動作與姿態儀表</h1><div class="sub">裝置名稱：eric_1030　｜　動作程度與總運動量由晶片計算並透過 BLE 傳送</div></div><nav class="header-links"><a class="multi-link" href="/devices">附近所有 XIAO 裝置</a><a class="game-link" href="/game">烤雞遊戲</a></nav><div id="status" class="status">正在啟動…</div></header>
<section class="cards">
<div class="card"><div class="label">X 軸</div><span id="value-x" class="value">—</span><span class="unit">g</span></div>
<div class="card"><div class="label">Y 軸</div><span id="value-y" class="value">—</span><span class="unit">g</span></div>
<div class="card"><div class="label">Z 軸</div><span id="value-z" class="value">—</span><span class="unit">g</span></div>
<div class="card"><div class="label">動作激烈程度</div><div id="activity-animation" class="activity-animation rest" role="img" aria-label="目前動作程度：休息"><span id="activity-icon" class="activity-icon" aria-hidden="true">🧘</span><span id="activity-value" class="activity-value">休息</span></div><span id="motion-total" class="card-note">總運動量：0.0 g·秒</span></div>
</section>
<section class="flight-card">
<div class="flight-head"><h2>飛機靜態姿態</h2><div class="flight-note">依晶片目前的重力方向呈現傾斜</div></div>
<div class="flight-layout">
<div class="flight-scene">
<div class="flight-crosshair"></div>
<canvas id="aircraft3d" class="aircraft-canvas" aria-label="依晶片靜態姿態傾斜的 3D 飛機"></canvas>
</div>
<div class="attitude-readouts">
<div class="attitude-box"><div class="attitude-label">滾轉（前後 Y）</div><span id="roll-value" class="attitude-value">0.0°</span></div>
<div class="attitude-box"><div class="attitude-label">俯仰（左右 X）</div><span id="pitch-value" class="attitude-value">0.0°</span></div>
<div class="attitude-box"><div class="attitude-label">重力向量 Z</div><span id="gravity-z-value" class="attitude-value">0.000 g</span></div>
<p class="attitude-explain">飛機依晶片量到的重力向量計算滾轉與俯仰。保持晶片傾斜時，飛機會維持相同姿態；XYZ 折線圖仍顯示濾除重力後的動態加速度。</p>
</div>
</div>
</section>
<section class="chart-card">
<div class="chart-head"><h2>XYZ 動態折線圖</h2><div class="legend"><span><i class="dot" style="background:var(--blue)"></i>X 軸</span><span><i class="dot" style="background:var(--red)"></i>Y 軸</span><span><i class="dot" style="background:var(--green)"></i>Z 軸</span></div></div>
<canvas id="chart" aria-label="XYZ 加速度折線圖"></canvas>
<div class="hint">數值已扣除重力分量，單位為 g；畫面保留最近 600 筆資料。</div>
</section>
</main>
<script>
const canvas=document.getElementById("chart");
const ctx=canvas.getContext("2d");
const statusBox=document.getElementById("status");
const aircraftCanvas=document.getElementById("aircraft3d");
const aircraftContext=aircraftCanvas.getContext("2d");
const activityVisual=document.getElementById("activity-animation");
const colors={x:"#2563eb",y:"#dc2626",z:"#16a34a"};
const activityClasses={"休息":"rest","輕度":"light","激烈":"vigorous"};
const activityIcons={"休息":"🧘","輕度":"🚶","激烈":"🏃"};
function clamp(value,min,max){return Math.max(min,Math.min(max,value))}
const aircraftFaces=[];
function colorRgb(hex){return [parseInt(hex.slice(1,3),16),parseInt(hex.slice(3,5),16),parseInt(hex.slice(5,7),16)]}
function addTriangle(a,b,c,color){aircraftFaces.push({a,b,c,color:colorRgb(color)})}
function addFuselage(rings,color,segments=12){
  for(let row=0;row<rings.length-1;row++){
    const first=rings[row],second=rings[row+1];
    for(let i=0;i<segments;i++){
      const a=i*Math.PI*2/segments,b=(i+1)*Math.PI*2/segments;
      const p1=[first.rx*Math.cos(a),first.cy+first.ry*Math.sin(a),first.z];
      const p2=[first.rx*Math.cos(b),first.cy+first.ry*Math.sin(b),first.z];
      const p3=[second.rx*Math.cos(b),second.cy+second.ry*Math.sin(b),second.z];
      const p4=[second.rx*Math.cos(a),second.cy+second.ry*Math.sin(a),second.z];
      addTriangle(p1,p2,p3,color);addTriangle(p1,p3,p4,color);
    }
  }
}
function addPrism(outline,topY,bottomY,color){
  const top=outline.map(point=>[point[0],topY,point[1]]);
  const bottom=outline.map(point=>[point[0],bottomY,point[1]]);
  for(let i=1;i<top.length-1;i++){
    addTriangle(top[0],top[i],top[i+1],color);
    addTriangle(bottom[0],bottom[i+1],bottom[i],color);
  }
  for(let i=0;i<top.length;i++){
    const next=(i+1)%top.length;
    addTriangle(top[i],bottom[i],bottom[next],color);
    addTriangle(top[i],bottom[next],top[next],color);
  }
}
function addVerticalPrism(outline,halfWidth,color){
  const left=outline.map(point=>[-halfWidth,point[0],point[1]]);
  const right=outline.map(point=>[halfWidth,point[0],point[1]]);
  for(let i=1;i<left.length-1;i++){
    addTriangle(left[0],left[i],left[i+1],color);
    addTriangle(right[0],right[i+1],right[i],color);
  }
  for(let i=0;i<left.length;i++){
    const next=(i+1)%left.length;
    addTriangle(left[i],right[i],right[next],color);
    addTriangle(left[i],right[next],left[next],color);
  }
}
function addEllipsoid(center,scale,color,segments=10,rows=6){
  const rings=[];
  for(let row=0;row<=rows;row++){
    const angle=-Math.PI/2+row*Math.PI/rows;
    const radius=Math.cos(angle);
    rings.push({z:center[2]+scale[2]*Math.sin(angle),rx:scale[0]*radius,ry:scale[1]*radius,cy:center[1]});
  }
  addFuselage(rings,color,segments);
}
function buildAircraft(){
  addFuselage([
    {z:1.65,rx:.025,ry:.025,cy:0},{z:1.38,rx:.09,ry:.09,cy:0},{z:.82,rx:.15,ry:.14,cy:0},
    {z:.12,rx:.18,ry:.15,cy:0},{z:-.62,rx:.14,ry:.12,cy:0},{z:-1.18,rx:.09,ry:.08,cy:0},{z:-1.55,rx:.025,ry:.025,cy:0}
  ],"#dcecf5",14);
  addPrism([[0,.48],[1.82,-.06],[2.08,-.42],[-2.08,-.42],[-1.82,-.06]],.045,-.045,"#8fc4e2");
  addPrism([[0,-.93],[.78,-1.13],[.8,-1.35],[-.8,-1.35],[-.78,-1.13]],.025,-.035,"#80b5d4");
  addVerticalPrism([[0,-1.0],[.76,-1.48],[0,-1.42]],.055,"#6da8ca");
  addEllipsoid([0,.16,.38],[.105,.085,.48],"#398ab5",12,8);
  addEllipsoid([-.45,-.11,-.2],[.12,.105,.42],"#70899a");
  addEllipsoid([.45,-.11,-.2],[.12,.105,.42],"#70899a");
}
buildAircraft();
function rotatePoint(point,roll,pitch){
  const [x,y,z]=point;
  const rolledX=x*Math.cos(roll)-y*Math.sin(roll);
  const rolledY=x*Math.sin(roll)+y*Math.cos(roll);
  const pitchedY=rolledY*Math.cos(pitch)-z*Math.sin(pitch);
  const pitchedZ=rolledY*Math.sin(pitch)+z*Math.cos(pitch);
  return [rolledX,pitchedY,pitchedZ];
}
function dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
function unit(vector){const length=Math.hypot(...vector)||1;return vector.map(value=>value/length)}
function renderAircraft(latest){
  const bounds=aircraftCanvas.getBoundingClientRect();
  const ratio=window.devicePixelRatio||1;
  const width=Math.max(1,Math.round(bounds.width*ratio));
  const height=Math.max(1,Math.round(bounds.height*ratio));
  if(aircraftCanvas.width!==width||aircraftCanvas.height!==height){aircraftCanvas.width=width;aircraftCanvas.height=height}
  aircraftContext.setTransform(ratio,0,0,ratio,0,0);
  aircraftContext.clearRect(0,0,bounds.width,bounds.height);
  const roll=clamp(-Math.atan2(latest.gy,latest.gz),-.8,.8);
  const pitch=clamp(Math.atan2(latest.gx,Math.hypot(latest.gy,latest.gz)),-.7,.7);
  const camera=unit([3.8,3.1,7.2]);
  const right=unit([camera[2],0,-camera[0]]);
  const up=unit(cross(camera,right));
  const cameraDistance=7.8;
  const focal=Math.min(bounds.width,bounds.height)*1.48;
  const light=unit([-.45,.85,.62]);
  const faces=aircraftFaces.map(face=>{
    const points=[face.a,face.b,face.c].map(point=>rotatePoint(point,roll,pitch));
    const normal=unit(cross(points[1].map((v,i)=>v-points[0][i]),points[2].map((v,i)=>v-points[0][i])));
    const shade=.42+.58*Math.abs(dot(normal,light));
    const projected=points.map(point=>{
      const depth=cameraDistance-dot(point,camera);
      const scale=focal/depth;
      return {x:bounds.width/2+dot(point,right)*scale,y:bounds.height/2-dot(point,up)*scale,depth};
    });
    return {projected,depth:(projected[0].depth+projected[1].depth+projected[2].depth)/3,color:face.color.map(channel=>Math.round(channel*shade))};
  }).sort((a,b)=>b.depth-a.depth);
  aircraftContext.fillStyle="rgba(0,0,0,.2)";
  aircraftContext.beginPath();aircraftContext.ellipse(bounds.width/2,bounds.height*.74,bounds.width*.2,10,0,0,Math.PI*2);aircraftContext.fill();
  for(const face of faces){
    aircraftContext.beginPath();
    aircraftContext.moveTo(face.projected[0].x,face.projected[0].y);
    aircraftContext.lineTo(face.projected[1].x,face.projected[1].y);
    aircraftContext.lineTo(face.projected[2].x,face.projected[2].y);
    aircraftContext.closePath();
    aircraftContext.fillStyle=`rgb(${face.color[0]} ${face.color[1]} ${face.color[2]})`;
    aircraftContext.fill();
    aircraftContext.strokeStyle="rgba(31,69,93,.16)";
    aircraftContext.lineWidth=.55;
    aircraftContext.stroke();
  }
  document.getElementById("roll-value").textContent=`${(roll*180/Math.PI).toFixed(1)}°`;
  document.getElementById("pitch-value").textContent=`${(pitch*180/Math.PI).toFixed(1)}°`;
  document.getElementById("gravity-z-value").textContent=`${latest.gz.toFixed(3)} g`;
}
function drawChart(data){
  const rect=canvas.getBoundingClientRect();
  const ratio=window.devicePixelRatio||1;
  canvas.width=Math.max(1,Math.round(rect.width*ratio));
  canvas.height=Math.max(1,Math.round(rect.height*ratio));
  ctx.setTransform(ratio,0,0,ratio,0,0);
  const w=rect.width,h=rect.height,left=48,right=12,top=12,bottom=28;
  const plotW=w-left-right,plotH=h-top-bottom;
  ctx.clearRect(0,0,w,h);
  const values=data.flatMap(p=>[p.x,p.y,p.z]);
  const extent=Math.max(1,Math.ceil(Math.max(0.25,...values.map(v=>Math.abs(v)))*2)/2);
  ctx.font="12px system-ui, sans-serif";ctx.textAlign="right";ctx.textBaseline="middle";
  for(let i=0;i<=4;i++){
    const ratioY=i/4,y=top+plotH*ratioY,value=extent-ratioY*extent*2;
    ctx.strokeStyle=value===0?"#c5ceda":"#e8edf3";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w-right,y);ctx.stroke();
    ctx.fillStyle="#748094";ctx.fillText(value.toFixed(1),left-8,y);
  }
  ctx.strokeStyle="#e8edf3";ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(left,top+plotH);ctx.stroke();
  if(!data.length){ctx.fillStyle="#8792a2";ctx.textAlign="center";ctx.fillText("等待 BLE 動態資料…",left+plotW/2,top+plotH/2);return}
  for(const axis of ["x","y","z"]){
    ctx.strokeStyle=colors[axis];ctx.lineWidth=2;ctx.lineJoin="round";ctx.beginPath();
    data.forEach((point,index)=>{
      const x=left+(data.length<2?0:index/(data.length-1))*plotW;
      const y=top+(extent-point[axis])/(extent*2)*plotH;
      if(index===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
    });
    ctx.stroke();
  }
  ctx.fillStyle="#748094";ctx.textAlign="left";ctx.textBaseline="alphabetic";ctx.fillText("較早",left,h-5);ctx.textAlign="right";ctx.fillText("最新",w-right,h-5);
}
async function refresh(){
  try{
    const response=await fetch("/api/data",{cache:"no-store"});
    const payload=await response.json();
    statusBox.textContent=payload.status;
    statusBox.classList.toggle("on",payload.connected);
    const latest=payload.latest;
    if(latest){
      document.getElementById("value-x").textContent=latest.x.toFixed(3);
      document.getElementById("value-y").textContent=latest.y.toFixed(3);
      document.getElementById("value-z").textContent=latest.z.toFixed(3);
      const activityClass=activityClasses[latest.activity]||"rest";
      if(!activityVisual.classList.contains(activityClass)){activityVisual.className=`activity-animation ${activityClass}`}
      activityVisual.setAttribute("aria-label",`目前動作程度：${latest.activity}`);
      document.getElementById("activity-icon").textContent=activityIcons[latest.activity]||"🧘";
      document.getElementById("activity-value").textContent=latest.activity;
      document.getElementById("motion-total").textContent=latest.motion===null?"總運動量：未提供":`總運動量：${latest.motion.toFixed(1)} g·秒`;
      renderAircraft(latest);
    }
    drawChart(payload.samples);
  }catch(error){statusBox.textContent="無法連接本機資料服務";statusBox.classList.remove("on")}
}
window.addEventListener("resize",refresh);
setInterval(refresh,200);
refresh();
</script>
</body>
</html>'''


MULTI_PAGE = r'''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>附近 XIAO 裝置動作程度</title>
<style>
:root{color-scheme:light;--ink:#172033;--muted:#667085;--line:#e5eaf1}
*{box-sizing:border-box}body{margin:0;background:#f3f6fb;color:var(--ink);font-family:system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1000px;margin:0 auto;padding:28px 20px 40px}header{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:22px}h1{font-size:25px;margin:0 0 6px}.sub{color:var(--muted);font-size:14px}.status{padding:9px 13px;border-radius:999px;background:#eef2f7;color:#526070;font-size:14px;white-space:nowrap}.status.on{background:#dcfce7;color:#166534}
.device-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px}.device-card{background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:0 5px 20px #17203308;padding:18px}.device-name{font-size:14px;color:var(--muted);margin-bottom:10px;overflow-wrap:anywhere}.activity-animation{display:flex;align-items:center;gap:12px;min-height:76px;padding:10px 14px;border-radius:14px;transition:background-color .3s,color .3s}.activity-animation.rest{background:#eff6ff;color:#2563eb}.activity-animation.light{background:#fff7ed;color:#c2410c}.activity-animation.vigorous{background:#fef2f2;color:#dc2626}.activity-icon{display:inline-block;font-size:42px;line-height:1;transform-origin:50% 85%}.activity-value{font-size:25px;font-weight:700}.activity-animation.rest .activity-icon{animation:rest-breathe 2.2s ease-in-out infinite}.activity-animation.light .activity-icon{animation:walk-sway .75s ease-in-out infinite alternate}.activity-animation.vigorous .activity-icon{animation:run-bounce .32s ease-in-out infinite alternate}@keyframes rest-breathe{0%,100%{transform:translateY(0) scale(1)}50%{transform:translateY(-2px) scale(1.06)}}@keyframes walk-sway{0%{transform:translateY(1px) rotate(-7deg)}100%{transform:translateY(-3px) rotate(7deg)}}@keyframes run-bounce{0%{transform:translateY(2px) rotate(-12deg) scale(.96)}100%{transform:translateY(-5px) rotate(12deg) scale(1.08)}}
.scan-controls{display:flex;align-items:center;gap:10px;margin:0 0 18px}.scan-button{border:0;border-radius:10px;background:#2563eb;color:#fff;padding:10px 15px;font:600 14px system-ui,"Microsoft JhengHei",sans-serif;cursor:pointer;box-shadow:0 3px 10px #2563eb30}.scan-button:hover{background:#1d4ed8}.scan-button:disabled{opacity:.65;cursor:wait}.game-link{color:#2563eb;text-decoration:none;font-size:14px;font-weight:600;white-space:nowrap}
.empty{padding:44px 18px;text-align:center;color:var(--muted);background:#fff;border:1px dashed #cbd5e1;border-radius:16px}.back{display:inline-block;margin-top:22px;color:#2563eb;text-decoration:none;font-size:14px}
@media(prefers-reduced-motion:reduce){.activity-icon{animation:none!important}}@media(max-width:600px){main{padding:20px 12px}header{align-items:flex-start;flex-direction:column}}
</style>
</head>
<body>
<main>
<header><div><h1>附近 XIAO 裝置動作程度</h1><div class="sub">每台裝置只顯示晶片傳來的運動激烈程度</div></div><div id="scan-status" class="status">正在掃描…</div></header>
<div class="scan-controls"><button id="scan-button" class="scan-button" type="button">重新掃描並連線</button><span class="sub">重新連線附近使用本專案韌體的 XIAO 裝置</span><a class="game-link" href="/game">開啟烤雞遊戲</a></div>
<section id="device-grid" class="device-grid"></section>
<div id="empty-state" class="empty">正在尋找使用本專案韌體的 XIAO 裝置</div>
<a class="back" href="/">返回單台儀表板</a>
</main>
<script>
const grid=document.getElementById("device-grid");
const emptyState=document.getElementById("empty-state");
const scanStatus=document.getElementById("scan-status");
const scanButton=document.getElementById("scan-button");
const activityClasses={"休息":"rest","輕度":"light","激烈":"vigorous"};
const activityIcons={"休息":"🧘","輕度":"🚶","激烈":"🏃"};
function createDeviceCard(device){
  const card=document.createElement("article");card.className="device-card";card.dataset.address=device.address;
  const name=document.createElement("div");name.className="device-name";name.textContent=device.label;
  const visual=document.createElement("div");visual.className="activity-animation rest";visual.setAttribute("role","img");
  const icon=document.createElement("span");icon.className="activity-icon";icon.setAttribute("aria-hidden","true");
  const value=document.createElement("span");value.className="activity-value";
  visual.append(icon,value);card.append(name,visual);return card;
}
function updateDeviceCard(card,device){
  const activityClass=activityClasses[device.activity]||"rest";
  const visual=card.querySelector(".activity-animation");
  if(!visual.classList.contains(activityClass)){visual.className=`activity-animation ${activityClass}`}
  visual.setAttribute("aria-label",`動作激烈程度：${device.activity}`);
  visual.querySelector(".activity-icon").textContent=activityIcons[device.activity]||"🧘";
  visual.querySelector(".activity-value").textContent=device.activity;
}
async function refreshDevices(){
  try{
    const response=await fetch("/api/devices",{cache:"no-store"});
    const payload=await response.json();
    scanStatus.textContent=payload.status;
    scanStatus.classList.toggle("on",payload.devices.length>0);
    emptyState.hidden=payload.devices.length>0;
    const existing=new Map([...grid.children].map(card=>[card.dataset.address,card]));
    for(const device of payload.devices){
      let card=existing.get(device.address);
      if(!card){card=createDeviceCard(device);grid.append(card)}else{existing.delete(device.address)}
      updateDeviceCard(card,device);
    }
    for(const card of existing.values()){card.remove()}
  }catch(error){scanStatus.textContent="無法取得附近裝置資料";scanStatus.classList.remove("on")}
}
async function restartScan(){
  if(scanButton.disabled)return;
  scanButton.disabled=true;scanButton.textContent="正在重新掃描…";scanStatus.textContent="正在重新掃描並連線…";scanStatus.classList.remove("on");
  try{
    const response=await fetch("/api/scan/restart",{method:"POST",cache:"no-store"});
    const payload=await response.json();
    if(!response.ok)throw new Error(payload.error||"重新掃描失敗");
    scanStatus.textContent=payload.message;
    await refreshDevices();
  }catch(error){scanStatus.textContent="重新掃描失敗，請稍後再試"}
  finally{scanButton.disabled=false;scanButton.textContent="重新掃描並連線"}
}
scanButton.addEventListener("click",restartScan);
setInterval(refreshDevices,1000);refreshDevices();
</script>
</body>
</html>'''


GAME_PAGE = r'''<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>XIAO 烤雞大師</title>
<style>
:root{color-scheme:light;--ink:#34251c;--muted:#816d5e;--paper:#fffaf2;--line:#f0dfca;--orange:#ea6a28;--red:#cf321e}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(ellipse at top,#fff4df 0,#f8ead4 50%,#f3dfc1 100%);color:var(--ink);font-family:system-ui,"Microsoft JhengHei",sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 18px 38px}header{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:20px}.brand h1{margin:0 0 4px;font-size:25px}.brand p{margin:0;color:var(--muted);font-size:14px}.links{display:flex;gap:14px;flex-wrap:wrap}.links a{color:#a34419;text-decoration:none;font-weight:650;font-size:14px;white-space:nowrap}.game-layout{display:grid;grid-template-columns:1fr;gap:18px;align-items:stretch}.game-card,.score-card,.rules-card{background:var(--paper);border:1px solid var(--line);border-radius:22px;box-shadow:0 12px 34px #7c4b2012}.game-card{padding:16px}.stage{position:relative;display:grid;grid-template-columns:minmax(155px,.9fr) minmax(280px,1.35fr) minmax(205px,1.05fr);min-height:440px;overflow:hidden;border-radius:17px;background:linear-gradient(180deg,#fff0d4 0,#f8d89d 60%,#ebaa61 100%);transition:background .5s}.stage:before{position:absolute;inset:0;content:"";background:radial-gradient(ellipse at 50% 88%,#ffd57f 0,transparent 43%);opacity:.7;transition:opacity .4s;pointer-events:none}.stage.light{background:linear-gradient(180deg,#fff0d4 0,#f8cf8a 56%,#ec994c 100%)}.stage.vigorous{background:linear-gradient(180deg,#5c3027 0,#9a4425 49%,#e76b25 100%);animation:heat-pulse .45s ease-in-out infinite alternate}.stage.rest{background:linear-gradient(180deg,#e9f1f4 0,#d5e3e6 58%,#bdd0d1 100%)}.stage.burnt{background:linear-gradient(180deg,#463631 0,#4f382b 55%,#6f4024 100%)}.stage.rest:before{opacity:.1}.left-zone,.grill-zone,.counter-zone{position:relative;z-index:1;min-width:0;min-height:440px}.left-zone{display:flex;flex-direction:column;align-items:center;padding:18px 12px;background:#f5dfbe66;border-right:1px solid #9b633333}.grill-zone{overflow:visible;background:linear-gradient(180deg,#ffe8c455,#f1a94b33)}.counter-zone{display:flex;flex-direction:column;align-items:center;padding:18px 12px;background:#fff4e6a6;border-left:1px solid #9b633333}.zone-title{position:relative;z-index:2;margin:0 0 12px;color:#71452b;font-size:15px;font-weight:800;letter-spacing:.04em}.raw-tray{display:flex;min-height:126px;align-content:center;align-items:center;justify-content:center;flex-wrap:wrap;gap:2px;width:100%;padding:12px 6px;border:5px solid #a36a38;border-radius:14px;background:linear-gradient(145deg,#e0ae6d,#bd8042);box-shadow:inset 0 3px 8px #71451d44,0 5px 10px #683c2424}.raw-item{display:inline-block;font-size:43px;line-height:1;filter:hue-rotate(315deg) saturate(.58) brightness(1.22);transition:transform .3s}.raw-tray.taking .raw-item:first-child{animation:raw-picked .55s ease-in forwards}.raw-caption{margin-top:11px;color:#79573d;font-size:12px;font-weight:650;text-align:center}.raw-arrow{margin-top:auto;margin-bottom:32px;color:#a94c22;font-size:31px;animation:arrow-pulse .8s ease-in-out infinite alternate}.grill-zone .sun{right:8%;top:13%;width:56px;height:56px}.grill-zone .grill{left:50%;transform:translateX(-50%);width:76%}.grill-zone .flames{left:50%;transform:translateX(-50%);width:72%}.grill-zone .chef{top:2%}.counter-front{position:relative;display:flex;align-items:center;justify-content:center;gap:8px;width:100%;min-height:86px;margin-top:5px;padding:8px;border:3px solid #a96b3e;border-radius:12px 12px 5px 5px;background:linear-gradient(#d99b61,#a95f32);box-shadow:0 7px 0 #764125;color:#fff8eb;text-align:center}.cashier{font-size:43px;line-height:1;filter:drop-shadow(0 3px 3px #512d1d55)}.counter-label{font-size:13px;font-weight:800}.counter-plate{position:absolute;right:7px;bottom:8px;display:grid;width:42px;height:30px;place-items:center;border:3px solid #fff2d6;border-radius:50%;background:#ffe8bd;font-size:23px;opacity:0;transform:scale(.6);transition:opacity .2s,transform .2s}.counter-zone.receiving .counter-plate{opacity:1;transform:scale(1);animation:plate-arrive .5s ease-out}.queue-summary{display:flex;align-items:center;justify-content:space-between;width:100%;margin:20px 0 5px;color:#6e4b34;font-size:13px;font-weight:750}.queue-count{color:#b34b1d;font-size:18px;font-variant-numeric:tabular-nums}.customer-list{display:grid;grid-template-columns:repeat(4,minmax(34px,1fr));justify-items:center;align-content:start;gap:8px;width:100%;min-height:92px;padding:12px 6px;border-radius:13px;background:#f5e8d6}.customer{display:grid;width:36px;height:38px;place-items:center;border-radius:11px;background:#fffaf2;font-size:25px;filter:drop-shadow(0 2px 2px #512d1d18);transition:opacity .35s,transform .35s}.customer.leaving{opacity:0;transform:translateY(-28px) scale(.45) rotate(18deg)}.queue-note{min-height:34px;margin-top:10px;color:#80644e;font-size:12px;line-height:1.45;text-align:center}.game-over{position:absolute;z-index:10;inset:0;display:none;place-items:center;background:#261a16c9;backdrop-filter:blur(4px);color:#fff8eb;text-align:center}.stage.game-over .game-over{display:grid}.game-over-card{width:min(82%,390px);padding:26px 22px;border:1px solid #fff5d066;border-radius:22px;background:#4b2d21f2;box-shadow:0 15px 40px #1f120dcc}.game-over-card h2{margin:0 0 7px;font-size:36px}.game-over-card p{margin:0 0 18px;color:#f6d9b9}.restart-button{border:0;border-radius:11px;background:#f4a63e;color:#432516;padding:11px 18px;font:700 15px system-ui,"Microsoft JhengHei",sans-serif;cursor:pointer}.side{display:grid;grid-template-columns:minmax(190px,260px) 1fr;gap:14px}.stage.game-over:before{opacity:.16}
.sun{position:absolute;right:11%;top:9%;width:72px;height:72px;border-radius:50%;background:#fff9d7;box-shadow:0 0 40px #fff2b0aa;transition:all .5s}.rest .sun{background:#d4e2e3;box-shadow:none}.vigorous .sun{background:#ffb22f;box-shadow:0 0 68px #ff5b1c}.burnt .sun{opacity:.35}
.grill{position:absolute;bottom:45px;width:min(68%,360px);height:24px;border-radius:999px;background:linear-gradient(#7d5540,#593925);box-shadow:0 8px 0 #513321,0 13px 18px #713c2470}.grill:before,.grill:after{position:absolute;top:19px;width:13px;height:68px;border-radius:8px;background:#61412e;content:""}.grill:before{left:16%}.grill:after{right:16%}.flames{position:absolute;bottom:65px;display:flex;align-items:flex-end;justify-content:center;gap:8px;width:65%;height:170px;pointer-events:none}.flame{display:block;width:47px;height:0;border-radius:50% 50% 35% 35%;background:linear-gradient(0deg,#e9361d 0,#ff8b19 62%,#ffe780 100%);clip-path:polygon(50% 0,62% 25%,91% 42%,100% 68%,85% 91%,63% 100%,30% 97%,7% 80%,0 58%,20% 38%,34% 22%);opacity:0;transform:scale(.5);transform-origin:bottom center;transition:height .35s,opacity .25s,transform .3s;filter:drop-shadow(0 0 12px #ff7912)}.flame:nth-child(2){width:57px}.flame:nth-child(3){width:39px}.stage.light .flame{height:74px;opacity:1;transform:scale(1);animation:flame-dance .65s ease-in-out infinite alternate}.stage.light .flame:nth-child(2){height:102px;animation-delay:-.3s}.stage.light .flame:nth-child(3){height:62px;animation-delay:-.5s}.stage.vigorous .flame{height:145px;opacity:1;transform:scale(1.15);animation:flame-dance .22s ease-in-out infinite alternate}.stage.vigorous .flame:nth-child(2){height:177px;animation-delay:-.12s}.stage.vigorous .flame:nth-child(3){height:128px;animation-delay:-.18s}.stage.burnt .flame{height:32px;opacity:.34;filter:grayscale(.8)}
.chicken-wrap{position:absolute;z-index:2;top:32%;left:50%;translate:-50% 0;width:min(48%,280px);filter:drop-shadow(0 13px 8px #683c2440);transition:filter .4s}.chicken{width:100%;height:auto;overflow:visible}.stage.light .chicken-wrap{animation:roast-sway 2.2s ease-in-out infinite}.stage.vigorous .chicken-wrap{animation:shake .18s linear infinite}.stage.burnt .chicken-wrap{filter:grayscale(.78) brightness(.48) drop-shadow(0 14px 5px #160d0a);transform:rotate(-5deg)}.chicken-wrap.handoff-out{animation:chicken-to-counter .9s ease-in forwards!important}.chicken-wrap.burnt-out{filter:grayscale(.82) brightness(.48) drop-shadow(0 14px 5px #160d0a);animation:chicken-trash .65s ease-in forwards!important}.incoming-chicken{position:absolute;z-index:3;top:32%;left:50%;translate:-50% 0;width:min(48%,280px);filter:drop-shadow(0 13px 8px #683c2440);animation:fresh-chicken-in .9s cubic-bezier(.18,.76,.3,1) both}.incoming-chicken .chicken{filter:hue-rotate(320deg) saturate(.58) brightness(1.15)}.chicken-body{fill:url(#skin)}.glaze{fill:#ffd88a;opacity:.72}.wing{fill:#d87829;stroke:#a84f20;stroke-width:4}.leg{fill:none;stroke:#cf6c25;stroke-width:17;stroke-linecap:round}.bone{fill:#fff2d2;stroke:#d9bc8b;stroke-width:3}.seasoning{fill:#9b5126;opacity:.62}.char-mark{opacity:0;fill:#30231c;transition:opacity .2s}.burnt .char-mark{opacity:.85}
.chef{position:absolute;z-index:4;top:2%;left:50%;translate:-50% 0;display:flex;flex-direction:column;align-items:center;gap:2px;animation:chef-arrive .9s cubic-bezier(.18,.76,.3,1) both}.chef-icon{display:block;font-size:54px;line-height:1;filter:drop-shadow(0 5px 3px #633c2940);transform-origin:50% 100%}.chef-speech{max-width:150px;padding:8px 10px;border:1px solid #ead6bb;border-radius:12px;background:#fffdf7;color:#68452d;font-size:12px;font-weight:700;line-height:1.35;text-align:center;box-shadow:0 4px 14px #683c241c;opacity:0;transform:translateY(5px);transition:opacity .18s,transform .18s}.chef.resting .chef-speech,.chef.serving .chef-speech{opacity:1;transform:translateY(0)}.chef.resting .chef-icon{animation:chef-urge .48s ease-in-out infinite alternate}.chef.cooking .chef-icon{animation:chef-stir .58s ease-in-out infinite alternate}.chef.panic .chef-icon{animation:chef-panic .2s ease-in-out infinite alternate}.chef.serving .chef-icon{animation:chef-serve .38s ease-in-out 3 alternate}
.message{min-height:34px;padding:10px 4px 0;text-align:center;color:#865329;font-size:15px;font-weight:650}.message.alert{color:#a02b18}.control-row{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:3px;color:var(--muted);font-size:13px}.meter{height:11px;margin-top:9px;overflow:hidden;border-radius:999px;background:#f1e2cf}.meter-fill{width:0;height:100%;border-radius:inherit;background:linear-gradient(90deg,#f4bb48,#e76b24);transition:width .1s linear}.vigorous-meter .meter-fill{background:linear-gradient(90deg,#ff9d26,#d92418)}
.side{display:grid;grid-template-columns:minmax(190px,260px) 1fr;gap:14px}.score-card{padding:20px;text-align:center}.score-label{color:var(--muted);font-size:14px}.score{margin:0;color:#aa481d;font-size:62px;line-height:1.18;font-weight:800;font-variant-numeric:tabular-nums}.score-note{color:var(--muted);font-size:13px}.sensor-box{display:flex;align-items:center;justify-content:center;gap:8px;margin-top:14px;padding:9px;border-radius:12px;background:#f5eadb;color:#735b48;font-size:13px}.sensor-dot{width:9px;height:9px;border-radius:50%;background:#9aa3a8}.sensor-box.on .sensor-dot{background:#19a661;box-shadow:0 0 0 4px #19a66122}.rules-card{padding:18px 19px}.rules-card h2{margin:0 0 12px;font-size:16px}.rule{display:flex;gap:10px;margin:10px 0;color:#695646;font-size:13px;line-height:1.5}.rule-icon{flex:0 0 25px;font-size:19px;text-align:center}.rule strong{color:#3e2e23}.activity-pill{display:inline-block;min-width:42px;padding:4px 9px;border-radius:999px;background:#eee;color:#6a625b;text-align:center;font-weight:700}.activity-pill.light{background:#ffedc2;color:#a34d13}.activity-pill.vigorous{background:#ffe0d5;color:#b52717}.activity-pill.rest{background:#dce9ea;color:#466267}
@keyframes flame-dance{from{transform:scale(.92,1) rotate(-3deg)}to{transform:scale(1.07,.92) rotate(3deg)}}@keyframes roast-sway{0%,100%{transform:rotate(-2deg) translateY(0)}50%{transform:rotate(2deg) translateY(-3px)}}@keyframes shake{0%,100%{transform:translateX(-3px) rotate(-2deg)}50%{transform:translateX(3px) rotate(2deg)}}@keyframes heat-pulse{from{filter:saturate(1)}to{filter:saturate(1.22) brightness(1.05)}}@keyframes chicken-to-counter{0%{translate:-50% 0;transform:rotate(0) scale(1);opacity:1}100%{translate:75% 18px;transform:rotate(14deg) scale(.56);opacity:0}}@keyframes chicken-trash{0%{translate:-50% 0;opacity:1}100%{translate:-145% 110px;transform:rotate(-35deg) scale(.45);opacity:0}}@keyframes fresh-chicken-in{0%{translate:-190% 16px;transform:rotate(-20deg) scale(.72);opacity:0}75%{translate:-40% -4px;transform:rotate(5deg) scale(1.04);opacity:1}100%{translate:-50% 0;transform:rotate(0) scale(1);opacity:1}}@keyframes raw-picked{to{transform:translate(16px,-18px) scale(.3);opacity:0}}@keyframes raw-stocked{from{transform:translateY(-14px) scale(.5);opacity:0}to{transform:translateY(0) scale(1);opacity:1}}@keyframes arrow-pulse{from{transform:translateX(0);opacity:.5}to{transform:translateX(10px);opacity:1}}@keyframes plate-arrive{from{transform:scale(.5) rotate(-15deg)}to{transform:scale(1) rotate(0)}}@keyframes cashier-receive{from{transform:rotate(-8deg)}to{transform:rotate(8deg)}}@keyframes customer-wave{from{transform:translateY(0)}to{transform:translateY(-4px)}}@keyframes chef-arrive{0%{translate:calc(-50% + 170px) 160px;opacity:0;scale:.72}72%{translate:calc(-50% - 8px) -4px;opacity:1;scale:1.04}100%{translate:-50% 0;opacity:1;scale:1}}@keyframes chef-urge{from{transform:rotate(-6deg) translateY(0)}to{transform:rotate(7deg) translateY(-5px)}}@keyframes chef-stir{from{transform:rotate(-5deg) translateY(0)}to{transform:rotate(6deg) translateY(-4px)}}@keyframes chef-panic{from{transform:rotate(-11deg) translateY(0)}to{transform:rotate(11deg) translateY(-6px)}}@keyframes chef-serve{from{transform:rotate(-12deg) translateY(0)}to{transform:rotate(12deg) translateY(-7px)}}
.counter-zone.receiving .cashier,.counter-zone.picking .cashier{animation:cashier-receive .22s ease-in-out 3 alternate}.queue-count.danger{color:#c32119;animation:heat-pulse .3s ease-in-out infinite alternate}.raw-item.picked{animation:raw-picked .5s ease-in forwards}.raw-item.restocking{animation:raw-stocked .45s ease-out both}.customer:nth-child(3n){animation:customer-wave .8s ease-in-out infinite alternate}.customer:nth-child(3n+1){animation:customer-wave .8s ease-in-out -.35s infinite alternate}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{animation:none!important;scroll-behavior:auto!important;transition:none!important}}@media(max-width:680px){main{padding:18px 12px 28px}header{align-items:flex-start;flex-direction:column}.side{grid-template-columns:1fr 1fr}.stage{grid-template-columns:minmax(105px,.85fr) minmax(180px,1.2fr);grid-template-rows:340px auto;min-height:0}.left-zone,.grill-zone{min-height:340px}.counter-zone{grid-column:1/-1;min-height:245px;border-left:0;border-top:1px solid #9b633333}.raw-item{font-size:35px}.chicken-wrap,.incoming-chicken{top:34%;width:min(58%,260px)}.flames{width:78%}.score-card{padding:14px}.score{font-size:48px}.chef{top:2%}.chef-icon{font-size:48px}.chef-speech{max-width:125px;font-size:11px}}@media(max-width:430px){.side{grid-template-columns:1fr}.rules-card{padding:15px}.stage{grid-template-columns:minmax(90px,.75fr) minmax(165px,1.25fr);grid-template-rows:310px auto}.left-zone,.grill-zone{min-height:310px}.chef-icon{font-size:44px}.chef-speech{max-width:112px;padding:6px 7px}}
</style>
</head>
<body>
<main>
<header><div class="brand"><h1>🍗 XIAO 烤雞大師</h1><p>跟著感測器控制火候，烤出剛剛好的雞！</p></div><nav class="links"><a href="/">返回動作儀表</a><a href="/devices">附近所有 XIAO 裝置</a></nav></header>
<div class="game-layout">
<section class="game-card" aria-label="烤雞遊戲">
<div id="stage" class="stage rest">
<section class="left-zone">
<h2 class="zone-title">生雞備料</h2>
<div id="raw-tray" class="raw-tray"><span class="raw-item">🍗</span><span class="raw-item">🍗</span><span class="raw-item">🍗</span><span class="raw-item">🍗</span></div>
<div id="raw-caption" class="raw-caption">新鮮生雞，隨時備用</div>
<div class="raw-arrow" aria-hidden="true">➜</div>
</section>
<section id="grill-zone" class="grill-zone" aria-label="中央烤雞區">
<div class="sun"></div>
<div id="chicken-wrap" class="chicken-wrap">
<svg class="chicken" viewBox="0 0 360 260" role="img" aria-label="正在烤的雞">
<defs><linearGradient id="skin" x1="0" y1="0" x2=".8" y2="1"><stop offset="0" stop-color="#ffd47a"/><stop offset=".52" stop-color="#ec982f"/><stop offset="1" stop-color="#c65c22"/></linearGradient></defs>
<ellipse cx="180" cy="217" rx="130" ry="20" fill="#fffaf0" stroke="#ddc7a8" stroke-width="5"/>
<path class="leg" d="M116 151 Q92 171 72 187 M243 151 Q268 170 288 187"/><path class="bone" d="M62 181 Q51 175 47 185 Q43 196 57 198 L67 192 L77 199 Q90 198 86 186 Q82 177 72 184Z M278 182 Q268 176 264 186 Q260 197 274 199 L284 193 L294 200 Q307 199 303 187 Q299 178 289 185Z"/>
<path class="chicken-body" d="M104 148 C79 123 87 84 117 65 C141 49 164 54 180 65 C201 45 238 53 258 75 C285 105 273 147 246 166 C221 184 144 184 118 165Z"/>
<path class="wing" d="M115 104 C91 92 82 111 95 132 C105 148 125 148 139 137Z M245 104 C269 92 278 111 265 132 C255 148 235 148 221 137Z"/>
<path class="glaze" d="M125 83 Q151 65 169 81 Q151 88 143 104 Q136 113 124 105 Q116 98 125 83Z M194 71 Q226 62 244 87 Q228 83 215 96 Q205 103 196 92 Q190 83 194 71Z"/>
<path class="char-mark" d="M115 119 Q131 108 145 119 Q132 126 115 119Z M208 137 Q226 123 242 137 Q227 144 208 137Z M163 101 Q174 91 185 103 Q174 110 163 101Z"/>
<g class="seasoning"><circle cx="152" cy="123" r="3"/><circle cx="191" cy="145" r="3"/><circle cx="226" cy="111" r="2.5"/><circle cx="138" cy="146" r="2"/><circle cx="218" cy="156" r="2.5"/><circle cx="173" cy="78" r="2"/></g>
</svg>
</div>
<div id="chef" class="chef"><span id="chef-speech" class="chef-speech">快動一動，點起火來吧！</span><span class="chef-icon" role="img" aria-label="廚師">🧑‍🍳</span></div>
<div class="flames" aria-hidden="true"><i class="flame"></i><i class="flame"></i><i class="flame"></i></div>
<div class="grill" aria-hidden="true"></div>
</section>
<section id="counter-zone" class="counter-zone" aria-label="右側櫃台與等候客人">
<h2 class="zone-title">出餐櫃台</h2>
<div class="counter-front"><span class="cashier" role="img" aria-label="櫃台人員">🧑‍🍳</span><span class="counter-label">熟雞交給櫃台<br>客人取餐</span><span id="counter-plate" class="counter-plate" aria-hidden="true">🍗</span></div>
<div class="queue-summary"><span>排隊等候</span><span class="queue-count"><span id="queue-count">6</span> / 10</span></div>
<div id="customer-list" class="customer-list" aria-label="排隊客人"></div>
<div id="queue-note" class="queue-note">客人取餐後離開，隊伍太長就會打烊。</div>
</section>
<div class="game-over"><div class="game-over-card"><h2>遊戲結束</h2><p id="game-over-message">排隊客人超過 10 人，今天先打烊！</p><div id="final-score">目前分數：0</div><button id="restart-button" class="restart-button" type="button">再玩一次</button></div></div>
</div>
<div id="message" class="message" aria-live="polite">等待感測器資料，準備開烤！</div>
<div class="control-row"><span id="meter-label">烤製進度</span><span id="meter-value">0.0 / 5 秒</span></div>
<div id="meter" class="meter"><div id="meter-fill" class="meter-fill"></div></div>
</section>
<aside class="side">
<section class="score-card"><div class="score-label">目前分數</div><div id="score" class="score">0</div><div class="score-note">烤熟 +1　　烤焦 −1</div><div id="sensor-box" class="sensor-box"><span class="sensor-dot"></span><span id="sensor-status">等待晶片連線</span></div><div style="margin-top:12px">動作：<span id="activity" class="activity-pill rest">休息</span></div></section>
<section class="rules-card"><h2>遊戲規則</h2><div class="rule"><span class="rule-icon">🍗</span><span><strong>生雞在左：</strong>每次出餐後，從左邊取新雞掛上烤架。</span></div><div class="rule"><span class="rule-icon">🔥</span><span><strong>輕度：</strong>累積烤滿 5 秒，送到右側櫃台，客人取餐得 1 分。</span></div><div class="rule"><span class="rule-icon">💨</span><span><strong>激烈：</strong>火勢過大，持續 1.5 秒會烤焦並扣 1 分。</span></div><div class="rule"><span class="rule-icon">🌙</span><span><strong>休息：</strong>火焰熄滅，烤製進度暫停；排隊超過 10 人就結束。</span></div></section>
</aside>
</div>
</main>
<script>
const stage=document.getElementById("stage");
const grillZone=document.getElementById("grill-zone");
const rawTray=document.getElementById("raw-tray");
const rawCaption=document.getElementById("raw-caption");
const counterZone=document.getElementById("counter-zone");
const customerList=document.getElementById("customer-list");
const queueCountBox=document.getElementById("queue-count");
const queueCountLabel=document.querySelector(".queue-count");
const queueNote=document.getElementById("queue-note");
const scoreBox=document.getElementById("score");
const messageBox=document.getElementById("message");
const meter=document.getElementById("meter");
const meterFill=document.getElementById("meter-fill");
const meterLabel=document.getElementById("meter-label");
const meterValue=document.getElementById("meter-value");
const sensorBox=document.getElementById("sensor-box");
const sensorStatus=document.getElementById("sensor-status");
const activityPill=document.getElementById("activity");
const chef=document.getElementById("chef");
const chefSpeech=document.getElementById("chef-speech");
const finalScore=document.getElementById("final-score");
const restartButton=document.getElementById("restart-button");
let chickenWrap=document.getElementById("chicken-wrap");
let score=0;
let queueSize=6;
let gameOver=false;
let activity="休息";
let connected=false;
let previousConnected=false;
let cookSeconds=0;
let burnSeconds=0;
let burntUntil=0;
let lastTick=performance.now();
let lastArrival=performance.now();
let lastMessage="等待感測器資料，準備開烤！";
let lastAlert=false;
let handoffActive=false;
let handoffTimer=0;
let rawTimer=0;
let freshChickenNumber=0;
const customerArrivalMilliseconds=7600;
const customerFaces=["🧑","👩","👨","👧","🧔","👩‍🦰","👨‍🦱","👩‍🦳","🧒","👨‍🦰","👩‍🦱"];
function setMessage(text,alert=false){if(lastMessage!==text||lastAlert!==alert){messageBox.textContent=text;messageBox.classList.toggle("alert",alert);lastMessage=text;lastAlert=alert}}
function renderQueue(){
  queueCountBox.textContent=String(queueSize);queueCountLabel.classList.toggle("danger",queueSize>=9);customerList.replaceChildren();
  for(let index=0;index<queueSize;index++){
    const customer=document.createElement("span");customer.className="customer";customer.textContent=customerFaces[index%customerFaces.length];customer.setAttribute("aria-label",`排隊第 ${index+1} 位客人`);customerList.append(customer);
  }
}
function finishGame(){
  if(gameOver)return;
  gameOver=true;stage.classList.add("game-over");finalScore.textContent=`目前分數：${score}`;setMessage("排隊客人超過 10 人，遊戲結束！",true);queueNote.textContent="今日打烊，感謝客人耐心等候。";
}
function afterAnimation(element,callback,milliseconds){
  let finished=false;
  const finish=()=>{if(finished)return;finished=true;clearTimeout(handoffTimer);callback()};
  element.addEventListener("animationend",finish,{once:true});handoffTimer=setTimeout(finish,milliseconds);
}
function restockRawTray(){
  const rawItem=document.createElement("span");rawItem.className="raw-item restocking";rawItem.textContent="🍗";rawTray.append(rawItem);rawTimer=setTimeout(()=>rawItem.classList.remove("restocking"),500);
}
function bringFreshChicken(){
  if(gameOver){handoffActive=false;return}
  const outgoing=chickenWrap;const incoming=outgoing.cloneNode(true);freshChickenNumber++;
  incoming.removeAttribute("id");incoming.className="incoming-chicken";
  const gradient=incoming.querySelector("linearGradient");const chickenBody=incoming.querySelector(".chicken-body");
  if(gradient&&chickenBody){const gradientId=`skin-fresh-${freshChickenNumber}`;gradient.id=gradientId;chickenBody.style.fill=`url(#${gradientId})`}
  rawTray.classList.add("taking");rawCaption.textContent="取出新鮮生雞，掛上烤架";
  const rawItem=rawTray.querySelector(".raw-item");if(rawItem)rawItem.classList.add("picked");
  grillZone.append(incoming);
  if(rawItem)rawTimer=setTimeout(()=>{rawItem.remove();restockRawTray();rawTray.classList.remove("taking");rawCaption.textContent="新鮮生雞，隨時備用"},520);
  afterAnimation(incoming,()=>{
    outgoing.remove();incoming.id="chicken-wrap";incoming.className="chicken-wrap";chickenWrap=incoming;handoffActive=false;chef.classList.remove("serving");
    if(!gameOver)rawCaption.textContent="新鮮生雞，隨時備用";
  },1050);
}
function deliverCookedChicken(){
  if(handoffActive||gameOver)return;
  handoffActive=true;counterZone.classList.add("receiving");queueNote.textContent="熟雞送到櫃台，客人取餐中！";
  chef.classList.add("serving");chefSpeech.textContent="熟雞送到櫃台囉！";
  const outgoing=chickenWrap;outgoing.classList.add("handoff-out");
  afterAnimation(outgoing,()=>{
    outgoing.remove();
    if(gameOver){handoffActive=false;return}
    if(queueSize>0){const firstCustomer=customerList.firstElementChild;if(firstCustomer)firstCustomer.classList.add("leaving")}
    counterZone.classList.add("picking");queueNote.textContent=queueSize>0?"客人拿到烤雞，滿意地離開了！":"熟雞送達櫃台，等待下一位客人。";
    handoffTimer=setTimeout(()=>{
      if(queueSize>0){queueSize--;renderQueue()}
      counterZone.classList.remove("receiving","picking");chef.classList.remove("serving");bringFreshChicken();
    },430);
  },1000);
}
function discardBurntChicken(){
  if(handoffActive||gameOver)return;
  handoffActive=true;rawCaption.textContent="焦雞已丟棄，準備取新雞";
  const outgoing=chickenWrap;outgoing.classList.add("burnt-out");
  afterAnimation(outgoing,()=>{outgoing.remove();bringFreshChicken()},760);
}
function render(now){
  const seconds=Math.min(.5,Math.max(0,(now-lastTick)/1000));lastTick=now;
  if(connected&&!gameOver&&now-lastArrival>=customerArrivalMilliseconds){lastArrival=now;queueSize++;renderQueue();queueNote.textContent="新客人加入隊伍！請加快出餐。";if(queueSize>10)finishGame()}
  if(gameOver){stage.className="stage rest game-over";requestAnimationFrame(render);return}
  let mode="rest";
  if(!connected){mode="rest";setMessage("請確認 XIAO 已連線；連線後就能開始烤雞。")}
  else if(burntUntil>now){mode="burnt";setMessage("烤焦了！扣 1 分，正在換一隻新雞。",true)}
  else{
    if(burntUntil&&now>=burntUntil){burntUntil=0;burnSeconds=0;discardBurntChicken();setMessage("焦雞丟棄，從左側取一隻新雞！")}
    if(activity==="輕度"){
      mode="light";burnSeconds=0;if(!handoffActive)cookSeconds+=seconds;
      if(cookSeconds>=5){score+=1;cookSeconds=0;deliverCookedChicken();setMessage("烤熟了！得分 +1，送到右側櫃台！")}
      else setMessage("火候剛好，繼續烤！")
    }else if(activity==="激烈"){
      mode="vigorous";if(!handoffActive)burnSeconds+=seconds;
      if(burnSeconds>=1.5){score-=1;cookSeconds=0;burnSeconds=0;burntUntil=now+1200;mode="burnt";setMessage("烤焦了！扣 1 分，正在換一隻新雞。",true)}
      else setMessage("火太大了！快放輕動作，雞快烤焦了！",true)
    }else{mode="rest";burnSeconds=0;setMessage(cookSeconds>0?"火焰熄了，雞先休息，進度已暫停。":"休息中，火焰熄滅了。")}
  }
  const stageClass=`stage ${mode}`;if(stage.className!==stageClass)stage.className=stageClass;
  chef.classList.toggle("resting",mode==="rest"&&connected);
  chef.classList.toggle("cooking",mode==="light");
  chef.classList.toggle("panic",mode==="vigorous"||mode==="burnt");
  if(mode==="rest"&&connected){const prompt=`排隊 ${queueSize} 位客人在等！快動一動！`;if(chefSpeech.textContent!==prompt)chefSpeech.textContent=prompt}
  activityPill.textContent=connected?activity:"未連線";
  activityPill.className=`activity-pill ${activity==="激烈"?"vigorous":activity==="輕度"?"light":"rest"}`;
  scoreBox.textContent=String(score);
  if(mode==="vigorous"){
    meter.classList.add("vigorous-meter");meterLabel.textContent="烤焦危險";meterValue.textContent=`${burnSeconds.toFixed(1)} / 1.5 秒`;meterFill.style.width=`${Math.min(100,burnSeconds/1.5*100)}%`;
  }else{
    meter.classList.remove("vigorous-meter");meterLabel.textContent="烤製進度";meterValue.textContent=`${cookSeconds.toFixed(1)} / 5 秒`;meterFill.style.width=`${Math.min(100,cookSeconds/5*100)}%`;
  }
  requestAnimationFrame(render);
}
async function readSensor(){
  try{
    const response=await fetch("/api/data",{cache:"no-store"});
    const payload=await response.json();
    connected=Boolean(payload.connected&&payload.latest&&payload.latest.motion!==null);
    if(connected&&!previousConnected)lastArrival=performance.now();
    previousConnected=connected;
    if(connected)activity=payload.latest.activity||"休息";
    sensorStatus.textContent=connected?`感測器已連線：${payload.device}`:"等待晶片連線";
    sensorBox.classList.toggle("on",connected);
  }catch(error){connected=false;previousConnected=false;sensorStatus.textContent="無法取得感測器資料";sensorBox.classList.remove("on")}
}
restartButton.addEventListener("click",()=>window.location.reload());
renderQueue();setInterval(readSensor,300);readSensor();requestAnimationFrame(render);
</script>
</body>
</html>'''


def log(message: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {message}", flush=True)


def update_scan_status(status: str) -> None:
    with state_lock:
        connected_count = sum(1 for device in device_states.values() if device.get("connected"))
        connection_state["connected"] = connected_count > 0
        new_status = f"已連線 {connected_count} 台 XIAO 裝置" if connected_count else status
        changed = connection_state["status"] != new_status
        connection_state["status"] = new_status
    if changed:
        log(new_status)


def mark_device_discovered(address: str, name: str) -> None:
    global primary_device_address
    with state_lock:
        current = device_states.setdefault(address, {"connected": False, "activity": None})
        current["name"] = name
        current["label"] = f"{name}（{address[-5:]}）"
        current["last_seen"] = time.time()
        preferred = device_states.get(primary_device_address or "", {})
        if name == DEVICE_NAME and preferred.get("name") != DEVICE_NAME:
            primary_device_address = address
            samples.clear()
        elif primary_device_address is None:
            primary_device_address = address


def update_device_connection(address: str, name: str, connected: bool) -> None:
    with state_lock:
        current = device_states.setdefault(address, {"name": name, "activity": None})
        current["name"] = name
        current["label"] = f"{name}（{address[-5:]}）"
        current["connected"] = connected
        current["last_seen"] = time.time()
        connected_count = sum(1 for device in device_states.values() if device.get("connected"))
        connection_state["connected"] = connected_count > 0
        new_status = f"已連線 {connected_count} 台 XIAO 裝置" if connected_count else "正在掃描附近使用本專案韌體的 XIAO 裝置…"
        changed = connection_state["status"] != new_status
        connection_state["status"] = new_status
    if changed:
        log(f"{name} 連線狀態已更新：{new_status}")


def notification_handler(rx_buffer: bytearray, address: str):
    def handle_notification(sender, data: bytearray) -> None:
        rx_buffer.extend(data)
        while len(rx_buffer) >= PACKET_SIZE:
            packet = bytes(rx_buffer[:PACKET_SIZE])
            del rx_buffer[:PACKET_SIZE]
            timestamp_ms, x_mg, y_mg, z_mg, gravity_x_mg, gravity_y_mg, gravity_z_mg, motion_raw, activity_level = struct.unpack(PACKET_FORMAT, packet)
            # 活動代碼 0 代表 04 只回報加速度與重力向量。
            sample = {
                "t": timestamp_ms / 1000.0,
                "x": x_mg / 1000.0,
                "y": y_mg / 1000.0,
                "z": z_mg / 1000.0,
                "gx": gravity_x_mg / 1000.0,
                "gy": gravity_y_mg / 1000.0,
                "gz": gravity_z_mg / 1000.0,
                "motion": int.from_bytes(motion_raw, "little") / 1000.0 if activity_level != 0 else None,
                "activity": {0: "未分類", 1: "休息", 2: "輕度", 3: "激烈"}.get(activity_level, "休息"),
            }
            with state_lock:
                current = device_states.setdefault(address, {"connected": True})
                current["activity"] = sample["activity"]
                current["motion"] = sample["motion"]
                current["last_seen"] = time.time()
                if address == primary_device_address:
                    samples.append(sample)
                connection_state["last_sample"] = time.time()
    return handle_notification


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/game":
            body = GAME_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/devices":
            body = MULTI_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/devices":
            with state_lock:
                connected_devices = [
                    {
                        "address": address,
                        "label": state.get("label", state.get("name", "XIAO 裝置")),
                        "activity": state.get("activity", "休息"),
                    }
                    for address, state in device_states.items()
                    if state.get("connected") and state.get("activity")
                ]
            status = connection_state["status"]
            payload = {"status": status, "devices": connected_devices}
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/data":
            with state_lock:
                payload = {
                    "connected": connection_state["connected"],
                    "status": connection_state["status"],
                    "device": connection_state["device"],
                    "samples": list(samples),
                }
            payload["latest"] = payload["samples"][-1] if payload["samples"] else None
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self) -> None:
        global ble_event_loop, scan_restart_event
        path = urlparse(self.path).path
        if path != "/api/scan/restart":
            self.send_error(404)
            return
        loop = ble_event_loop
        restart_event = scan_restart_event
        if loop is None or restart_event is None or loop.is_closed():
            self.send_error(503, "藍牙接收器尚未就緒")
            return
        loop.call_soon_threadsafe(restart_event.set)
        with state_lock:
            connection_state["status"] = "正在重新啟動掃描並連線…"
        log("收到手動重新掃描要求，準備重新連線附近裝置")
        body = json.dumps({"message": "正在重新掃描並連線…"}, ensure_ascii=False).encode("utf-8")
        self.send_response(202)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string: str, *args) -> None:
        return


async def connect_to_device(
    device,
    address: str,
    name: str,
    connection_semaphore: asyncio.Semaphore,
) -> None:
    rx_buffer = bytearray()
    client = BleakClient(device, timeout=15.0)
    try:
        async with connection_semaphore:
            await client.connect()
            await client.start_notify(
                UART_TX_UUID, notification_handler(rx_buffer, address)
            )
            update_device_connection(address, name, True)
        while client.is_connected:
            await asyncio.sleep(0.5)
    except asyncio.CancelledError:
        raise
    except Exception as error:
        log(f"{name} 連線中斷或失敗：{error}")
    finally:
        if client.is_connected:
            try:
                await client.disconnect()
            except Exception as error:
                log(f"{name} 中斷連線時發生錯誤：{error}")
        update_device_connection(address, name, False)


async def receive_ble() -> None:
    global ble_event_loop, scan_restart_event
    ble_event_loop = asyncio.get_running_loop()
    scan_restart_event = asyncio.Event()
    connection_semaphore = asyncio.Semaphore(MAX_PARALLEL_CONNECTIONS)
    connection_tasks: dict[str, asyncio.Task] = {}
    service_uuid = UART_SERVICE_UUID.lower()

    async def disconnect_all_devices() -> None:
        for task in connection_tasks.values():
            task.cancel()
        if connection_tasks:
            await asyncio.gather(*connection_tasks.values(), return_exceptions=True)
        connection_tasks.clear()

    while True:
        try:
            if scan_restart_event.is_set():
                scan_restart_event.clear()
                await disconnect_all_devices()
                update_scan_status("正在重新掃描附近使用本專案韌體的 XIAO 裝置…")
                log("舊連線已清理，立即開始新一輪藍牙掃描")
                continue
            scan_task = asyncio.create_task(
                BleakScanner.discover(timeout=5.0, return_adv=True)
            )
            restart_task = asyncio.create_task(scan_restart_event.wait())
            await asyncio.wait(
                (scan_task, restart_task), return_when=asyncio.FIRST_COMPLETED
            )
            if scan_restart_event.is_set():
                scan_restart_event.clear()
                scan_task.cancel()
                restart_task.cancel()
                await asyncio.gather(scan_task, return_exceptions=True)
                await asyncio.gather(restart_task, return_exceptions=True)
                await disconnect_all_devices()
                update_scan_status("正在重新掃描附近使用本專案韌體的 XIAO 裝置…")
                log("舊連線已清理，立即開始新一輪藍牙掃描")
                continue
            restart_task.cancel()
            await asyncio.gather(restart_task, return_exceptions=True)
            if scan_restart_event.is_set():
                continue
            discovered = scan_task.result()
            found_count = 0
            for device, advertisement in discovered.values():
                advertised_services = {
                    value.lower() for value in (advertisement.service_uuids or [])
                }
                if service_uuid not in advertised_services:
                    continue

                address = device.address
                name = advertisement.local_name or device.name or "XIAO BLE Sense"
                normalized_name = name.casefold()
                project_name = DEVICE_NAME.casefold()
                if not (
                    normalized_name == project_name
                    or normalized_name.startswith(project_name + "_")
                ):
                    continue

                found_count += 1
                mark_device_discovered(address, name)
                task = connection_tasks.get(address)
                if task is None or task.done():
                    connection_tasks[address] = asyncio.create_task(
                        connect_to_device(device, address, name, connection_semaphore)
                    )

            if not found_count:
                update_scan_status("正在掃描附近使用本專案韌體的 XIAO 裝置…")
            try:
                await asyncio.wait_for(scan_restart_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
        except asyncio.CancelledError:
            raise
        except Exception as error:
            update_scan_status(f"藍牙掃描發生錯誤：{error}")
            await asyncio.sleep(2.0)


def main() -> None:
    server = ThreadingHTTPServer((WEB_HOST, WEB_PORT), DashboardHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    log(f"網頁儀表板已啟動：http://{WEB_HOST}:{WEB_PORT}")
    try:
        asyncio.run(receive_ble())
    except KeyboardInterrupt:
        log("收到停止指令，正在關閉服務")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
