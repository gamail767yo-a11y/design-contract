/* Fixed synthetic fixture only. Node 22+ built-in WebSocket, official installed Mac Chrome.
 * No user browser, no remote site, no arbitrary HTML/path arguments to renderer.
 * node capture-mac.mjs /private/owned/qa/fresh-output
 */
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import crypto from "node:crypto";
import {spawn} from "node:child_process";
import {fileURLToPath} from "node:url";

const HOME = path.dirname(fileURLToPath(import.meta.url));
const PLAN_SHA = "30d6852ce3f0eccf6642c34b0a2c9bb326f01cac367b31c11584d8cc0422a623";
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const REVISIONS = ["base", "approved-cta", "overflow", "hidden-cta", "brand-drift", "focus-loss", "layout-drift"];
const VIEWPORTS = [["desktop",1440,900],["mobile",390,844]];
const MAX_ONE=4*1024*1024, MAX_TOTAL=64*1024*1024;
const startedMs=Date.now(), startedMono=performance.now();
const captureRunId="capture-"+crypto.randomBytes(16).toString("hex");
const digest = b=>crypto.createHash("sha256").update(b).digest("hex");
const delay = ms=>new Promise(resolve=>setTimeout(resolve,ms));
function remaining(){ const n=120000-(performance.now()-startedMono); if(n<0)throw Error("fixture deadline exceeded"); return Math.min(7000,Math.ceil(n)); }
function assert(x,message){if(!x)throw Error(message);}
function outputJson(p,v){const body=JSON.stringify(v);assert(Buffer.byteLength(body)<=65536,"bounded metadata");fs.writeFileSync(p,body+"\n",{flag:"wx",mode:0o600});}
function readPlan(){
 const bytes=fs.readFileSync(path.join(HOME,"capture-plan.json"));
 assert(bytes.length<=128*1024&&digest(bytes)===PLAN_SHA,"exact fixture plan mismatch");
 const p=JSON.parse(bytes.toString("utf8"));
 assert(p.kind==="fixture-plan-not-observed"&&p.site_id==="northwind-fixture","unexpected plan");
 assert(p.revisions.length===7,"fixture count");
 for(let i=0;i<7;i++) {
  const r=p.revisions[i];
  assert(r.revision===REVISIONS[i]&&digest(Buffer.from(r.html,"utf8"))===r.source_sha256,"fixture identity mismatch");
 }
 return p;
}
class CDP {
 constructor(ws) {
  this.ws=ws;this.seq=0;this.pending=new Map;this.events=new Set;
  ws.addEventListener("message",event=>{
   let m;try{m=JSON.parse(event.data);}catch{return;}
   if(m.id!==undefined){const p=this.pending.get(m.id);if(p){this.pending.delete(m.id);clearTimeout(p.timer);
    if(m.error)p.reject(Error("CDP "+p.method+": "+String(m.error.message).slice(0,150)));else p.resolve(m.result||{});}
   } else {for(const fn of this.events)fn(m);}
  });
  const rejectAll=()=>{for(const p of this.pending.values()){clearTimeout(p.timer);p.reject(Error("CDP closed"));}this.pending.clear();};
  ws.addEventListener("close",rejectAll);
  ws.addEventListener("error",rejectAll);
 }
 static async connect(url) {
  const ws=new WebSocket(url);
  await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>{try{ws.close();}catch{} reject(Error("CDP connect timeout"));},remaining());
   ws.addEventListener("open",()=>{clearTimeout(timer);resolve();},{once:true});
   ws.addEventListener("error",()=>{clearTimeout(timer);reject(Error("CDP connect failed"));},{once:true});
  });
  return new CDP(ws);
 }
 send(method,params={},sessionId) {
  const id=++this.seq;
  return new Promise((resolve,reject)=>{
   let timeout;try{timeout=remaining();}catch(e){reject(e);return;}
   const timer=setTimeout(()=>{this.pending.delete(id);reject(Error("CDP timeout: "+method));},timeout);
   this.pending.set(id,{method,timer,resolve,reject});
   try{this.ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));}
   catch(e){clearTimeout(timer);this.pending.delete(id);reject(e);}
  });
 }
 close(){try{this.ws.close();}catch{}}
}
async function getSocket(profile,child){
 const file=path.join(profile,"DevToolsActivePort");
 for(let i=0;i<100;i++){
  remaining();
  if(child.exitCode!==null||child.signalCode!==null)throw Error("fresh Chrome exited before CDP");
  if(fs.existsSync(file)){
   const s=fs.readFileSync(file,"utf8").trim().split(/\r?\n/);
   const port=Number(s[0]);
   assert(s.length===2&&Number.isInteger(port)&&port>=1024&&port<=65535&&/^\/devtools\/browser\/[0-9A-Fa-f-]{10,}$/.test(s[1]),"invalid local CDP port");
   return "ws://127.0.0.1:"+port+s[1];
  }
  await delay(100);
 }
 throw Error("fresh local CDP not available");
}
async function evalValue(client,sessionId,expression){
 const r=await client.send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true},sessionId);
 if(r.exceptionDetails||!r.result||!("value" in r.result))throw Error("fixed evaluation incomplete");
 return r.result.value;
}
async function snap(client,sessionId){
 const r=await client.send("Page.captureScreenshot",{format:"png",fromSurface:true,captureBeyondViewport:false},sessionId);
 assert(typeof r.data==="string"&&r.data.length<=Math.ceil(MAX_ONE*4/3)+8,"screenshot byte limit");
 const b=Buffer.from(r.data,"base64");
 assert(b.length>=33&&b.length<=MAX_ONE&&b.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])),"PNG header/byte limit");
 return b;
}
async function captureOne(c,p,revision,width,height,viewportId,stage) {
 const {browserContextId}=await c.send("Target.createBrowserContext",{disposeOnDetach:true});
 let sid, listener;let requests=0,eventError=false;
 try {
  const {targetId}=await c.send("Target.createTarget",{url:"about:blank",browserContextId});
  ({sessionId:sid}=await c.send("Target.attachToTarget",{targetId,flatten:true}));
  listener=m=>{
   if(m.sessionId!==sid)return;
   if(m.method==="Network.requestWillBeSent")requests++;
   if(m.method==="Fetch.requestPaused"){requests++;
    c.send("Fetch.failRequest",{requestId:m.params.requestId,errorReason:"BlockedByClient"},sid).catch(()=>{eventError=true;});}
  };
  c.events.add(listener);
  const send=(m,params={})=>c.send(m,params,sid);
  await send("Page.enable");await send("Runtime.enable");await send("Network.enable");
  await send("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await send("Fetch.enable",{patterns:[{urlPattern:"*",requestStage:"Request"}]});
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  await send("Emulation.setTouchEmulationEnabled",{enabled:false});
  await send("Emulation.setLocaleOverride",{locale:"en-US"});
  await send("Emulation.setTimezoneOverride",{timezoneId:"UTC"});
  await send("Emulation.setEmulatedMedia",{features:[{name:"prefers-color-scheme",value:"light"},{name:"prefers-reduced-motion",value:"reduce"}]});
  const tree=await send("Page.getFrameTree");
  await send("Page.setDocumentContent",{frameId:tree.frameTree.frame.id,html:revision.html});
  await evalValue(c,sid,"(async()=>{await document.fonts.ready; return true;})()");
  const measurements=await evalValue(c,sid,"("+p.measure_js+")()");
  const rest=await snap(c,sid);
  await send("Input.dispatchKeyEvent",{type:"rawKeyDown",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  await send("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",code:"Tab",windowsVirtualKeyCode:9});
  const focus=await evalValue(c,sid,"("+p.focus_js+")()");
  const marked=await snap(c,sid);
  assert(!eventError&&requests===0,"fixture page attempted network request");
  for(const b of [rest,marked])assert(b.readUInt32BE(16)===width&&b.readUInt32BE(20)===height,"actual screenshot viewport mismatch");
  const stem=revision.revision+"-"+viewportId;
  fs.writeFileSync(path.join(stage,stem+"-rest.png"),rest,{flag:"wx",mode:0o600});
  fs.writeFileSync(path.join(stage,stem+"-keyboard.png"),marked,{flag:"wx",mode:0o600});
  const row={kind:"local-cdp-observation",site_id:p.site_id,revision:revision.revision,viewport_id:viewportId,
    capture_run_id:captureRunId,capture_started_ms:startedMs,capture_observed_ms:Date.now(),source_sha256:revision.source_sha256,
    page_requests:requests,measurements,focus};
  outputJson(path.join(stage,stem+"-raw.json"),row);
  return rest.length+marked.length;
 } finally {
  if(listener)c.events.delete(listener);
  await c.send("Target.disposeBrowserContext",{browserContextId});
 }
}
async function waitStopped(child) {
 for(let i=0;i<25;i++){if(child.exitCode!==null||child.signalCode!==null)return true;await delay(100);}
 if(child.exitCode===null&&child.signalCode===null)child.kill("SIGTERM");
 for(let i=0;i<25;i++){if(child.exitCode!==null||child.signalCode!==null)return true;await delay(100);}
 return false;
}
async function main(){
 const p=readPlan();
 assert(process.platform==="darwin","this runner requires already installed official Mac Chrome");
 assert(typeof WebSocket==="function","Node built-in WebSocket unavailable");
 assert(process.argv.length===3,"expected one fresh private QA output path");
 fs.accessSync(CHROME,fs.constants.X_OK);
 const out=path.resolve(process.argv[2]);
 assert(!fs.existsSync(out)&&fs.statSync(path.dirname(out)).isDirectory(),"output not fresh or parent missing");
 const stage=fs.mkdtempSync(path.join(path.dirname(out),"dc-capture-stage-"),{encoding:"utf8"});
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),"dc-capture-chrome-"),{encoding:"utf8"});
 let client,child,stopped=false,total=0;
 try{
  child=spawn(CHROME,["--headless=new","--user-data-dir="+profile,"--remote-debugging-port=0",
   "--remote-debugging-address=127.0.0.1","--disable-background-networking","--disable-component-update","--disable-default-apps",
   "--disable-extensions","--disable-sync","--no-first-run","--no-default-browser-check","--metrics-recording-only","--mute-audio",
   "--force-color-profile=srgb","about:blank"],{stdio:"ignore",shell:false});
  let launchError;child.on("error",e=>{launchError=e;});
  const socket=await getSocket(profile,child);if(launchError)throw launchError;
  client=await CDP.connect(socket);
  const version=await client.send("Browser.getVersion");
  assert(typeof version.product==="string"&&version.product.length<=150,"browser version unavailable");
  const runtime={browser_version:version.product,runner:"node-cdp-"+process.versions.node,
   platform:os.type()+"-"+os.release(),arch:os.arch()};
  for(const rev of p.revisions)for(const [viewportId,w,h] of VIEWPORTS){
   total+=await captureOne(client,p,rev,w,h,viewportId,stage);
   assert(total<=MAX_TOTAL,"screenshot batch budget exceeded");
  }
  outputJson(path.join(stage,"batch-raw.json"),{kind:"local-cdp-raw",site_id:p.site_id,plan_sha256:PLAN_SHA,
   capture_run_id:captureRunId,capture_started_ms:startedMs,capture_finished_ms:Date.now(),runtime,captures:14,screenshot_bytes:total});
  try{await client.send("Browser.close");}catch{}client.close();client=undefined;
  stopped=await waitStopped(child);assert(stopped,"fresh browser termination unconfirmed");
  assert(!fs.existsSync(out),"output appeared during capture");fs.renameSync(stage,out);
  console.log("CAPTURE_RAW_OK",captureRunId,"14 rows, no page requests");
 } finally {
  if(client){try{await client.send("Browser.close");}catch{}client.close();}
  if(child&&!stopped) stopped=await waitStopped(child);
  if(stopped||!child)fs.rmSync(profile,{recursive:true,force:true});
  if(fs.existsSync(stage))fs.rmSync(stage,{recursive:true,force:true});
 }
}
if(process.argv[2]==="--check-plan"){
 try {const p=readPlan();console.log("FIXTURE_PLAN_ONLY",p.revisions.length,"revisions, no browser launch");}
 catch(e){console.error("PLAN_UNAVAILABLE",String(e.message).slice(0,180));process.exitCode=2;}
}else main().catch(e=>{console.error("CAPTURE_UNAVAILABLE",String(e.message).slice(0,200));process.exitCode=2;});
