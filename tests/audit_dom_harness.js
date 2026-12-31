/* Deterministic DOM execution of production script; no browser/layout claim. */
"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const raw=fs.readFileSync(process.argv[2],"utf8"),script=fs.readFileSync(process.argv[3],"utf8"),m=JSON.parse(raw);
let focused=null;
class Node{
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.listeners={};this.style={};this.dataset={};this.disabled=false;this._text="";}
 set textContent(x){this.children=[];this._text=String(x);}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join("");}
 append(...xs){this.children.push(...xs);}
 replaceChildren(...xs){this.children=xs;this._text="";}
 setAttribute(k,v){this.attrs[k]=v;}
 addEventListener(k,v){this.listeners[k]=v;}
 focus(){focused=this;}
 scrollIntoView(){}
 click(){if(!this.disabled&&this.listeners.click)this.listeners.click();}
}
const ids={};
for(const k of ["audit-model","outcome","outcome-word","outcome-detail","baseline-binding","candidate-binding","intent-detail","intent-list","summary","coverage-list","coverage-note","target-count","selection-note","target-list","target-detail"])ids[k]=new Node("div");
ids["audit-model"].textContent=raw;
const filters=["all","protected","intent","unknown"].map(f=>{let b=new Node("button");b.dataset.filter=f;return b;});
const document={getElementById:k=>ids[k],createElement:t=>new Node(t),querySelectorAll:q=>q==="[data-filter]"?filters:[]};
vm.runInNewContext(script,{document,window:{matchMedia:()=>({matches:true})},JSON,Set,Map,String,Number,Object,Math});
const recursive=(x,p)=>x.children.flatMap(c=>[...(p(c)?[c]:[]),...recursive(c,p)]);
const find=(x,p)=>recursive(x,p)[0];
const all=m.targets.flatMap(t=>t.fields),counts=Object.fromEntries(["pass","fail","unknown"].map(s=>[s,all.filter(f=>f.status===s).length]));
assert.equal(ids["outcome-word"].textContent.toLowerCase(),m.outcome);
assert(ids["outcome-detail"].textContent.includes(counts.fail+" failed · "+counts.unknown+" unknown · "+counts.pass+" passed"));
assert(ids["baseline-binding"].textContent.includes(m.baseline_revision)&&ids["baseline-binding"].textContent.includes(m.baseline_digest));
assert(ids["candidate-binding"].textContent.includes(m.candidate_revision)&&ids["candidate-binding"].textContent.includes(m.intent_digest));
assert(ids["coverage-list"].textContent.includes("Semantic")&&ids["coverage-list"].textContent.includes("Token")&&ids["coverage-list"].textContent.includes("Visual"));
assert.equal(ids["target-list"].children.length,m.targets.length);
assert(ids["target-detail"].textContent.includes("screenshots and source site are not embedded"));
if(m.outcome==="fail"){
 filters[1].click();
 assert.equal(ids["target-list"].children.length,1);
 ids["target-list"].children[0].click();
 assert(ids["target-detail"].textContent.includes("Focus indicator"));
 assert(ids["target-detail"].textContent.includes("Outside fixture intent"));
 assert(ids["target-detail"].textContent.includes("A protected field changed"));
 assert(ids["coverage-note"].textContent.includes("protected field regression"));
 assert.equal(focused,ids["target-detail"]);
 find(ids["target-detail"],x=>x.tag==="button"&&x.textContent.includes("Back")).click();
 assert.equal(focused,ids["target-list"].children[0]);
 filters[2].click();assert(ids["selection-note"].textContent.includes("outside the filter"));
 ids["target-list"].children[0].click();
 assert(ids["target-detail"].textContent.includes("Spacing")&&ids["target-detail"].textContent.includes("Intended change"));
}
if(m.outcome==="pass"){
 filters[1].click();assert(ids["target-list"].textContent.includes("No targets match"));
 filters[2].click();assert(ids["target-list"].children.length>=1);
 ids["target-list"].children[0].click();assert(ids["target-detail"].textContent.includes("Intended change"));
}
if(m.outcome==="unknown"){
 filters[3].click();
 assert(ids["target-list"].children.length>0);
 ids["target-list"].children[0].click();
 if(process.argv[4]==="missing-viewport"){
   assert(ids["coverage-note"].textContent.includes("No matching candidate target evidence at 390 × 844 px"));
   assert(ids["target-detail"].textContent.includes("Candidate target evidence missing"));
   assert(ids["target-detail"].textContent.includes("Change unknown"));
   assert(!ids["coverage-note"].textContent.includes("at 1440"));
 }else{
   assert(ids["coverage-note"].textContent.includes("Missing comparator evidence is not treated as pass"));
   assert(!ids["coverage-note"].textContent.includes("No matching candidate target evidence at"));
   assert(ids["target-detail"].textContent.includes("No matching comparator evidence"));
 }
}
assert.equal(ids["audit-model"].textContent,raw);
console.log("DOM PASS: exact fixture outcome and scope aliases, field coverage, filters, preserved/intent/protected/unknown evidence, pinned selection, focus/back, no source rendering.");
