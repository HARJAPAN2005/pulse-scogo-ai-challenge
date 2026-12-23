"use strict";
const $=id=>document.getElementById(id);
const key=location.hash.slice(1);
history.replaceState(null,"","/");
const ws=new WebSocket("ws://"+location.host+"/stream");
const canvas=$("surface"),ctx=canvas.getContext("2d",{willReadFrequently:true});
const buttons=Array.from(document.querySelectorAll(".hit"));
const names=["inbox","notes","tasks"];
const pages={
  inbox:["Mira · Project review moved to Friday","Sam · Your design draft is ready"],
  notes:["Research · Compare OCR against changed layouts","Planning · Review the latency measurements"],
  tasks:["□ Verify the updated workspace","□ Check the voice correction example"]
};
const label=s=>s[0].toUpperCase()+s.slice(1);
const order=i=>names[(i+version)%3];
let requested=false;
const sentAt=new Map();
let version=0,seq=0,armed=false,ready=false,playing=false,closed=false;
let state,screenStream,micStream,audio,video,ref,mode="App canvas",moving=false;
let lastFrame=0,lastOffer="",started=0,screenPending=false,micPending=false;
const images=[0,1,2].map(n=>{const i=new Image();i.src="/board"+n;return i});
const scratch=document.createElement("canvas"),crop=document.createElement("canvas");
crop.width=960;crop.height=260;
const scan=scratch.getContext("2d",{willReadFrequently:true}),cut=crop.getContext("2d",{willReadFrequently:true});
function rgb(gray){
  const pixels=new Uint8Array(960*260);
  for(let j=0,i=0;j<pixels.length;j++,i+=4)
    pixels[j]=(77*gray[i]+150*gray[i+1]+29*gray[i+2])>>8;
  return pixels;
}
function draw(){
  ctx.drawImage(images[version%3],0,0);
  ctx.fillStyle="#ff1177";ctx.fillRect(0,0,18,18);
  ctx.fillStyle="#16f4bf";ctx.fillRect(942,242,18,18);
  ref=rgb(ctx.getImageData(0,0,960,260).data);
  buttons.forEach((b,i)=>b.setAttribute("aria-label",label(order(i))));
}
function section(name){
  if(!names.includes(name)) return;
  $("title").textContent=label(name);
  $("rows").replaceChildren(...pages[name].map(s=>{
    const p=document.createElement("p");p.textContent=s;return p;
  }));
}
buttons.forEach((b,i)=>b.onclick=()=>section(order(i)));
function stop(reason="Stopped · reopen private link"){
  closed=true;armed=false;
  for(const s of [screenStream,micStream]) if(s)s.getTracks().forEach(t=>t.stop());
  if(audio && audio.state!=="closed") audio.close().catch(()=>{});
  if(video)video.srcObject=null;
  if(ws.readyState<2)ws.close();
  if(scratch.width) scratch.width=1;
  cut.clearRect(0,0,960,260);
  $("network").textContent=reason;$("permission").textContent="Stopped";
  $("words").textContent="Audio off";$("status").textContent="Session closed";
  document.querySelectorAll("button").forEach(b=>b.disabled=true);
}
function send(data){
  if(closed||ws.readyState!==1)return false;
  if(ws.bufferedAmount>1000000){stop("Local channel overloaded");return false}
  ws.send(data);return true;
}
function updateSource(){
  $("source").textContent=mode+(micStream?" · live mic":" · synthetic clips");
}
// Only a calibrated board crop can cross the loopback connection.
function readBoard(){
  if(!video) return rgb(ctx.getImageData(0,0,960,260).data);
  if(video.readyState<2||!video.videoWidth||!video.videoHeight)return;
  const scale=Math.min(1,1920/video.videoWidth,1200/video.videoHeight);
  const w=Math.round(video.videoWidth*scale),h=Math.round(video.videoHeight*scale);
  if(scratch.width!==w||scratch.height!==h){scratch.width=w;scratch.height=h;}
  scan.drawImage(video,0,0,w,h);
  const data=scan.getImageData(0,0,w,h).data;
  const a=[0,0,0],b=[0,0,0];
  for(let y=0;y<h;y+=2)for(let x=0;x<w;x+=2){
    const i=4*(y*w+x),r=data[i],g=data[i+1],v=data[i+2];
    let mark;
    if(r>200&&g<65&&v>75&&v<165) mark=a;
    else if(r<78&&g>193&&v>145&&v<235)mark=b;
    if(mark){mark[0]+=x;mark[1]+=y;mark[2]++;}
  }
  if(a[2]<6||b[2]<6)return;
  const ax=a[0]/a[2],ay=a[1]/a[2];
  const sx=(b[0]/b[2]-ax)/942,sy=(b[1]/b[2]-ay)/242;
  if(sx<.35||sy<.35||Math.abs(sx-sy)>.025)return;
  cut.drawImage(scratch,ax-9*sx+.5,ay-9*sy+.5,960*sx,260*sy,0,0,960,260);
  const gray=rgb(cut.getImageData(0,0,960,260).data);
  let err=0;
  for(let i=0;i<gray.length;i++)err+=Math.abs(gray[i]-ref[i]);
  if(err/gray.length>12)return;
  // Require the word strokes in each control, not just a similar background.
  for(let mid=160;mid<960;mid+=320){
    let overlap=0,union=0;
    for(let y=95;y<165;y++)for(let x=mid-105;x<mid+105;x++){
      const k=y*960+x,ink=gray[k]<130,expected=ref[k]<130;
      if(ink||expected)union++;
      if(ink&&expected)overlap++;
    }
    if(!union||overlap/union<.55)return;
  }
  return gray;
}
function capture(){
  if(closed||!ready||!state||moving||ws.bufferedAmount>250000)return;
  const pixels=readBoard();
  if(!pixels){
    $("hint").textContent="Keep the Pulse board visible in the shared view";
    $("arm").disabled=true;
    if(armed){requested=false;armed=false;send("stop");}
    return;
  }
  $("hint").textContent="Local processing only · No recording";
  lastFrame=performance.now();
  const frame=new Uint8Array(pixels.length+9),view=new DataView(frame.buffer);
  frame[0]=1;view.setUint32(1,version);view.setUint32(5,++seq);frame.set(pixels,9);sentAt.set(seq,lastFrame);sentAt.delete(seq-30);send(frame);
}
function execute(s){
  const o=s.offer;
  if(!o)return;
  const i=names.indexOf(o.target),slot=(i-version%3+3)%3;
  const [x,y]=o.point;
  const btn=buttons[slot];
  const r=canvas.getBoundingClientRect();
  const actual=document.elementFromPoint(r.left+x*r.width/960,r.top+y*r.height/260);
  if(!requested||!armed||!s.armed||closed||moving||document.hidden||!document.hasFocus()||s.version!==version||
    i<0||!Number.isInteger(x)||!Number.isInteger(y)||Math.abs(x-160-320*slot)>98||
    Math.abs(y-130)>56||actual!==btn||order(slot)!==o.target||lastOffer===o.token||
    performance.now()-lastFrame>250||o.ttl<=0||!sentAt.has(o.seq)||performance.now()-sentAt.get(o.seq)>315||!readBoard()){
    requested=false;send("stop");armed=false;return;
  }
  lastOffer=o.token;btn.click();mark("view-change");
  if($("title").textContent===label(o.target))send("receipt:"+o.token);
}
ws.onopen=()=>send(key);
ws.onclose=()=>{if(!closed)stop("Disconnected · reopen private link")};
ws.onmessage=event=>{
  if(closed)return;
  const s=state=JSON.parse(event.data);
  if(s.version===version)moving=false;
  $("network").textContent="Connected · local";
  for(const b of $("samples").children)b.disabled=!!micStream||playing||screenPending||micPending||!s.frames;
  for(const id of ["frames","ocr","drops"])$(id).textContent=s[id];
  $("words").textContent=s.words||"Waiting for audio";
  $("status").textContent=s.status;
  $("receipt").textContent=s.receipts+" confirmed switches";
  armed=s.armed&&requested;
  $("permission").textContent=armed?"Actions enabled":"Read only";
  $("arm").textContent=armed?"Revoke actions":"Allow view changes";
  $("arm").disabled=!armed&&(!s.frames||playing||moving||micPending||screenPending||performance.now()-lastFrame>250);
  execute(s);
};
$("move").onclick=()=>{
  if(!ready||moving||closed)return;
  moving=true;version++;draw();send("rotate");
};
$("arm").onclick=()=>{
  if(armed){requested=false;armed=false;send("stop");}
  else {requested=true;send("enable");}
};
$("stop").onclick=()=>stop();
window.addEventListener("pagehide",()=>stop());
window.addEventListener("keydown",e=>{if(e.key==="Escape")stop()});
document.addEventListener("visibilitychange",()=>{if(document.hidden&&!screenPending&&!micPending)stop()});
function mark(name){
  performance.clearMarks(name);
  performance.mark(name);
}
function audioBlock(type,bytes){
  const msg=new Uint8Array(bytes.byteLength+1);msg[0]=type;msg.set(new Uint8Array(bytes),1);send(msg);
}
const wait=ms=>new Promise(r=>setTimeout(r,Math.max(0,ms)));
async function play(name){
  if(playing||closed||micStream||micPending||screenPending||!state?.frames)return;
  playing=true;
  try{
    const raw=await (await fetch("/pcm/"+name)).arrayBuffer();
    send("sample");started=performance.now();performance.mark("fixture-start");
    for(let i=0;i<raw.byteLength&&!closed;i+=1280){
      const end=Math.min(raw.byteLength,i+1280);
      await wait(started+end/32-performance.now());
      audioBlock(2,raw.slice(i,end));
    }
    mark("fixture-end");send("end");await wait(400);
  }catch{stop("Sample failed")}
  finally{playing=false}
}
for(const b of $("samples").children)b.onclick=()=>play(b.dataset.name);
$("share").onclick=async()=>{
  if(!state||screenPending||screenStream||playing||micStream||micPending)return;
  requested=false;armed=false;send("stop");screenPending=true;
  try{
    const stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
    if(closed){stream.getTracks().forEach(t=>t.stop());return}
    screenStream=stream;
    stream.getVideoTracks()[0].onended=()=>stop();
    video=document.createElement("video");video.muted=true;video.srcObject=stream;
    await video.play();mode="Shared view";updateSource();
    $("share").disabled=true;
  }catch{if(screenStream)stop("Screen unavailable");else $("network").textContent="Sharing cancelled"}
  finally{screenPending=false}
};
$("mic").onclick=async()=>{
  if(!state||playing||closed||micPending||micStream||screenPending)return;
  micPending=true;
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1},video:false});
    if(closed){stream.getTracks().forEach(t=>t.stop());return}
    micStream=stream;
    stream.getAudioTracks()[0].onended=()=>stop();
    audio=new AudioContext({sampleRate:16000});
    if(audio.sampleRate!==16000)throw Error();
    await audio.audioWorklet.addModule("/audio.js");
    const work=new AudioWorkletNode(audio,"pulse-pcm");
    send("mic");work.port.onmessage=e=>audioBlock(3,e.data);
    audio.createMediaStreamSource(stream).connect(work);work.connect(audio.destination);
    await audio.resume();updateSource();$("mic").disabled=true;
    for(const b of $("samples").children)b.disabled=true;
  }catch{if(micStream)stop("Microphone failed");else $("status").textContent="Microphone declined"}
  finally{micPending=false}
};
Promise.all(images.map(i=>i.decode())).then(()=>{
  draw();ready=true;
  setInterval(()=>{try{capture()}catch{stop("Capture failed")}},40);
}).catch(()=>stop("Missing board"));
