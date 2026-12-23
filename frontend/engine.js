(function(root){
"use strict";
const zones=[
["MVP Colony",17.744,83.333],["Maddilapalem",17.732,83.315],["Gajuwaka",17.690,83.210],["NAD Junction",17.740,83.235],["Madhurawada",17.810,83.355],["Rushikonda",17.786,83.388],["RK Beach",17.718,83.328],["Dwaraka Nagar",17.729,83.303],["Arilova",17.765,83.318]
];
const types={medical:"Ambulance",fire:"Fire engine",police:"Police unit",rescue:"Rescue team"};
const defaultWeights=[45,20,25,10], labels=["Severity","People affected","Time sensitivity","Waiting time"];
function loc(z){return zones.find(x=>x[0]===z)||zones[0]}
function dist(a,b){const aa=loc(a),bb=loc(b);const lat=(aa[1]+bb[1])/2*Math.PI/180;return Math.hypot((aa[1]-bb[1])*111.2,(aa[2]-bb[2])*111.2*Math.cos(lat))*1.25}
function eta(a,b){return Math.max(3,Math.round(dist(a,b)*2.4+2))}
function parts(i,clock){return [Number(i.severity),Math.min(i.people*10,100),Number(i.sensitivity),Math.min(Math.max(0,clock-i.created)/30*100,100)]}
function weightedScore(i,s){const w=(s&&s.weights)||defaultWeights, sum=w.reduce((a,b)=>a+b,0)||100;return Math.round(parts(i,s?s.clock:0).reduce((a,v,j)=>a+v*w[j],0)/sum)}
function score(i,s){return weightedScore(i,s)}
function aiScore(i,s){const p=s&&s.aiPredictions&&s.aiPredictions[i.id];const v=p&&p.urgency_score;return Number.isFinite(v)?Math.max(0,Math.min(100,Number(v))):null}
function safetyRule(i,s){
const ws=weightedScore(i,s), ai=s&&s.aiEnabled!==false?aiScore(i,s):null;
const criticalFlag=Boolean(i.critical), weightedCritical=ws>=80, aiCritical=ai!==null&&ai>=80;
const effective=ai!==null?ai:ws;
const safetyOverride=ai!==null&&ai<80&&(criticalFlag||weightedCritical);
const source=ai!==null?"ai_simulation":"weighted_fallback";
const pr=criticalFlag||weightedCritical||aiCritical?"Critical":effective>=60?"High":effective>=40?"Medium":"Low";
return {weightedScore:ws,aiScore:ai,effectiveScore:Math.round(effective),rawEffectiveScore:effective,priority:pr,criticalFlag,weightedCritical,aiCritical,safetyOverride,source};
}
function effectiveScore(i,s){return safetyRule(i,s).effectiveScore}
function priority(i,s){return safetyRule(i,s).priority}
function seed(){
let s={clock:605,weights:[...defaultWeights],incidents:[],resources:[],hospitals:[],audit:[],calls:[],approvals:[],previous:[],plan:[],shortages:[],scenario:"Overview",seq:110};
const incident=(id,title,zone,severity,people,sensitivity,created,needs,critical=false,cap="standard",extra={})=>({id,title,zone,severity,people,sensitivity,created,needs,critical,cap,status:"Open",details:"Simulated report; dispatcher verification required.",...extra});
s.incidents=[
incident("INC-101","Building fire","MVP Colony",95,8,95,590,{medical:2,fire:2,police:1,rescue:1},true,"advanced"),
incident("INC-102","Road traffic collision","Maddilapalem",90,3,90,594,{medical:1,police:1},true,"standard"),
incident("INC-103","Critical medical request","Gajuwaka",90,1,95,598,{medical:1},true,"advanced"),
incident("INC-104","Water rescue request","RK Beach",70,2,85,597,{rescue:1,medical:1},false,"standard"),
incident("INC-105","Traffic obstruction","NAD Junction",45,3,50,589,{police:1}),
incident("INC-106","Minor injury","Dwaraka Nagar",25,1,30,600,{medical:1}),
incident("INC-107","Assisted patient transport","Arilova",50,1,65,580,{medical:1},false,"standard",{status:"Responding"}),
incident("INC-108","Reported smoke","Madhurawada",65,1,60,601,{fire:1}),
incident("INC-109","Public safety assistance","Rushikonda",35,2,30,602,{police:1}),
incident("INC-110","Medical assessment","NAD Junction",45,1,45,603,{medical:1})
];
const resource=(id,dept,zone,cap=1,equipment="standard",status="Available",mission=null,provider="City response",extra={})=>({id,dept,zone,capacity:cap,equipment,status,mission,provider,onboard:status==="Transporting",maxKm:25,...extra});
s.resources=[
resource("AMB-01","medical","Dwaraka Nagar",1,"standard","En route","INC-106"),
resource("AMB-02","medical","Arilova",1,"advanced","Transporting","INC-107","City response",{destination:"HOS-03"}),
resource("AMB-03","medical","Maddilapalem",1,"advanced"),
resource("AMB-04","medical","MVP Colony",1,"advanced"),
resource("AMB-05","medical","Madhurawada",1,"standard","Available",null,"DFA Hospital (demo)"),
resource("AMB-06","medical","Gajuwaka",1,"advanced","Unavailable"),
resource("AMB-07","medical","NAD Junction",1,"advanced","Available",null,"West Zone Medical (demo)"),
resource("AMB-08","medical","Rushikonda",1,"standard","Available",null,"Coastal Medical (demo)"),
...["MVP Colony","Gajuwaka","NAD Junction","Madhurawada"].map((z,i)=>resource("FIR-0"+(i+1),"fire",z,4,"standard",i===3?"Unavailable":"Available")),
...["Dwaraka Nagar","Maddilapalem","Gajuwaka","NAD Junction","RK Beach"].map((z,i)=>resource("POL-0"+(i+1),"police",z,2)),
...["RK Beach","Arilova","Madhurawada"].map((z,i)=>resource("RES-0"+(i+1),"rescue",z,4,"specialist"))
];
s.hospitals=[
{id:"HOS-01",name:"DFA Hospital (demo)",zone:"Madhurawada",capacity:3,advanced:true,available:true},
{id:"HOS-02",name:"West Zone Medical (demo)",zone:"NAD Junction",capacity:2,advanced:true,available:true},
{id:"HOS-03",name:"North Zone Medical (demo)",zone:"Arilova",capacity:3,advanced:true,available:true},
{id:"HOS-04",name:"Coastal Medical (demo)",zone:"Rushikonda",capacity:2,advanced:false,available:true},
{id:"HOS-05",name:"South City Medical (demo)",zone:"Gajuwaka",capacity:2,advanced:true,available:true},
{id:"HOS-06",name:"Central Care Hospital (demo)",zone:"Maddilapalem",capacity:1,advanced:false,available:true}
];return s
}
const active=i=>i.status!=="Closed";
function locked(r){return r.mission&&["En route","On scene","Transporting","Transfer pending"].includes(r.status)}
function eligible(r,i,dept){return r.dept===dept&&r.status==="Available"&&!r.mission&&(dept!=="medical"||i.cap!=="advanced"||r.equipment==="advanced")&&r.capacity>=({medical:1,fire:3,police:2,rescue:2}[dept]||1)&&dist(r.zone,i.zone)<=r.maxKm}
function slotKey(id,d){return id+"|"+d}
function optimize(s){
const incidents=s.incidents.filter(active),resources=s.resources;
const existing=resources.filter(r=>locked(r)&&r.status!=="Transfer pending"&&incidents.some(i=>i.id===r.mission));
const count={};existing.forEach(r=>{const k=slotKey(r.mission,r.dept);count[k]=(count[k]||0)+1});
const slots=[];
for(const i of incidents)for(const [d,n] of Object.entries(i.needs))for(let j=0;j<Math.max(0,n-(count[slotKey(i.id,d)]||0));j++)slots.push({i,d,j});
const avail=resources.filter(r=>r.status==="Available"&&!r.mission);
const N=2+avail.length+slots.length,S=N-2,T=N-1,g=Array.from({length:N},()=>[]);
function edge(a,b,cap,cost,meta){const f={to:b,rev:g[b].length,cap,cost,meta};g[a].push(f);g[b].push({to:a,rev:g[a].length-1,cap:0,cost:-cost});}
avail.forEach((r,a)=>edge(S,a,1,0));
slots.forEach((sl,b)=>edge(avail.length+b,T,1,0));
avail.forEach((r,a)=>slots.forEach((sl,b)=>{if(!eligible(r,sl.i,sl.d))return;let urgency=effectiveScore(sl.i,s);let benefit=(priority(sl.i,s)==="Critical"?100000000:0)+100000+urgency*1000-eta(r.zone,sl.i.zone)*10;edge(a,avail.length+b,1,-benefit,{r,sl})}));
let flow=0;while(1){const D=Array(N).fill(Infinity),P=Array(N).fill(null),inq=Array(N).fill(false);const q=[S];D[S]=0;inq[S]=true;for(let p=0;p<q.length;p++){let u=q[p];inq[u]=false;g[u].forEach((e,k)=>{if(e.cap>0&&D[e.to]>D[u]+e.cost){D[e.to]=D[u]+e.cost;P[e.to]=[u,k];if(!inq[e.to]){q.push(e.to);inq[e.to]=true}}})}if(!P[T]||D[T]>=0)break;for(let v=T;v!==S;){let [u,k]=P[v],e=g[u][k];e.cap--;g[v][e.rev].cap++;v=u;}flow++;}
const plan=existing.map(r=>({resource:r.id,incident:r.mission,dept:r.dept,status:"Protected",eta:eta(r.zone,incidents.find(i=>i.id===r.mission).zone),distance:dist(r.zone,incidents.find(i=>i.id===r.mission).zone),hospital:r.destination||null}));
for(let a=0;a<avail.length;a++)for(const e of g[a])if(e.meta&&e.cap===0){let {r,sl}=e.meta;plan.push({resource:r.id,incident:sl.i.id,dept:r.dept,status:"Recommended",eta:eta(r.zone,sl.i.zone),distance:dist(r.zone,sl.i.zone),hospital:null})}
const missing=[];
for(const i of incidents)for(const [d,needed] of Object.entries(i.needs)){const served=plan.filter(p=>p.incident===i.id&&p.dept===d).length;if(served<needed)missing.push({incident:i.id,dept:d,needed,served,missing:needed-served})}
// Compute receiving facility suggestions without exceeding simulated capacity.
const remaining=Object.fromEntries(s.hospitals.map(h=>[h.id,h.available?h.capacity:0]));
for(const r of resources)if(r.destination&&locked(r)&&remaining[r.destination]>0)remaining[r.destination]--;
for(const p of plan.filter(x=>x.status==="Recommended"&&x.dept==="medical").sort((a,b)=>effectiveScore(incidents.find(i=>i.id===b.incident),s)-effectiveScore(incidents.find(i=>i.id===a.incident),s))){
const i=incidents.find(x=>x.id===p.incident);
const hs=s.hospitals.filter(h=>remaining[h.id]>0&&(i.cap!=="advanced"||h.advanced)).sort((a,b)=>eta(i.zone,a.zone)-eta(i.zone,b.zone));
if(hs.length){p.hospital=hs[0].id;remaining[p.hospital]--;}
}
return {plan,missing,flow,method:"Exact min-cost flow (resource assignment)",available:avail.length}
}
function revise(s,reason){s.previous=structuredClone(s.plan||[]);const result=optimize(s);s.plan=result.plan;s.shortages=result.missing;s.solver=result.method;s.lastReason=reason;s.audit.unshift({at:s.clock,event:"Recalculated",detail:reason});return s}
function findDiff(s){let old=new Map(s.previous.map(p=>[p.resource,p])),now=new Map(s.plan.map(p=>[p.resource,p]));return [...new Set([...old.keys(),...now.keys()])].map(id=>{const a=old.get(id),b=now.get(id);return {id,old:a,next:b,kind:!a?"New":!b?"Removed":a.incident!==b.incident||a.hospital!==b.hospital?"Changed":b.status==="Protected"?"Protected":"Unchanged"}})}
// Manual dispatch validates the same hard constraints as the optimizer.
function receivingOptions(s,i){
return s.hospitals.filter(h=>h.available&&(i.cap!=="advanced"||h.advanced)&&s.resources.filter(r=>locked(r)&&r.destination===h.id).length<h.capacity).sort((a,b)=>eta(i.zone,a.zone)-eta(i.zone,b.zone));
}
function remainingDemand(s,i,d){return Math.max(0,Number(i.needs[d]||0)-s.resources.filter(r=>r.mission===i.id&&r.dept===d&&locked(r)&&r.status!=="Transfer pending").length)}
function checkDispatch(s,incidentId,resourceId,hospitalId){
const i=s.incidents.find(x=>x.id===incidentId),r=s.resources.find(x=>x.id===resourceId);
if(!i||!active(i))return {ok:false,reason:"Incident is no longer active."};
if(!r||!eligible(r,i,r.dept))return {ok:false,reason:"Resource is unavailable, unsuitable or beyond its travel limit."};
if(!remainingDemand(s,i,r.dept))return {ok:false,reason:"This incident's requirement for that resource type is already covered."};
if(r.dept!=="medical"&&hospitalId)return {ok:false,reason:"Only medical assignments have a receiving facility."};
if(r.dept==="medical"&&hospitalId&&!receivingOptions(s,i).some(h=>h.id===hospitalId))return {ok:false,reason:"Receiving facility is unavailable, full or unsuitable."};
const transfer=s.resources.find(x=>x.status==="Transfer pending"&&x.mission===i.id&&x.dept===r.dept&&!x.replacement);
return {ok:true,i,r,transfer};
}
function dispatch(s,incidentId,resourceId,hospitalId,options={}){
const check=checkDispatch(s,incidentId,resourceId,hospitalId);
if(!check.ok)return check;
const {i,r,transfer}=check;
if(transfer&&!options.transferConfirmed)return {ok:false,reason:"Protected patient transfer requires documented crew, capability and destination review."};
if(transfer&&!hospitalId)return {ok:false,reason:"Confirm a receiving facility before authorizing the protected transfer."};
r.mission=i.id;r.status="En route";r.destination=hospitalId||null;r.onboard=false;delete r.tracking;i.status="Responding";
if(transfer)transfer.replacement=r.id;
s.approvals.unshift({at:s.clock,resource:r.id,incident:i.id,decision:options.manual?"Allocated manually":"Approved",dispatcher:options.dispatcher||"Dispatcher",note:options.note||""});
s.audit.unshift({at:s.clock,event:"Dispatch authorized",detail:r.id+" → "+i.id+" · "+(options.dispatcher||"Dispatcher")+(options.manual?" · manual selection":" · recommended")+(options.note?" · "+options.note:"")});
revise(s,(options.manual?"Dispatcher allocated ":"Dispatcher approved ")+r.id+" → "+i.id);
return {ok:true};
}
function approve(s,id,options={}){let p=s.plan.find(x=>x.resource===id&&x.status==="Recommended");return !!(p&&dispatch(s,p.incident,id,p.hospital,options).ok)}
// Tracking is a synthetic playback of an active mission; it never changes clinical state.
function trackingTarget(s,r){if(r.dept!=="medical")return null;const i=s.incidents.find(x=>x.id===r.mission),h=s.hospitals.find(x=>x.id===r.destination);if(r.status==="En route"&&i)return {zone:i.zone,label:i.title,id:i.id};if(r.status==="Transporting"&&h)return {zone:h.zone,label:h.name,id:h.id};return null}
function trackingState(s,r){const target=trackingTarget(s,r),a=loc(r.zone);if(!target){const stopped=["Breakdown","Transfer pending"].includes(r.status)&&r.lastPosition;return {lat:stopped?stopped[0]:a[1],lng:stopped?stopped[1]:a[2],target:null,progress:0,remaining:0,arrived:false}};
const duration=eta(r.zone,target.zone),key=[r.id,r.status,r.mission,target.id,r.zone].join("|");
if(!r.tracking||r.tracking.key!==key){const b=loc(target.zone),same=r.zone===target.zone;r.tracking={key,origin:[a[1]+(same?.003:0),a[2]-(same?.002:0)],destination:[b[1],b[2]],duration,elapsed:0}}
let t=r.tracking,progress=Math.min(1,t.elapsed/t.duration);
return {lat:t.origin[0]+(t.destination[0]-t.origin[0])*progress,lng:t.origin[1]+(t.destination[1]-t.origin[1])*progress,target,origin:t.origin,destination:t.destination,progress,remaining:Math.max(0,Math.ceil(t.duration-t.elapsed)),arrived:progress===1};
}
function trackingStep(s,minutes=1){if(!Number.isFinite(minutes)||minutes<0)return;for(const r of s.resources){let t=trackingState(s,r);if(t.target)r.tracking.elapsed=Math.min(r.tracking.duration,r.tracking.elapsed+minutes)}s.trackingClock=(s.trackingClock||0)+minutes;return s}
function breakdown(s,id){const r=s.resources.find(x=>x.id===id);if(!r)return;const location=trackingState(s,r);r.lastPosition=[location.lat,location.lng];const mission=r.mission,patient=r.onboard||r.status==="Transporting"||r.status==="On scene";r.status=patient?"Transfer pending":"Breakdown";r.onboard=patient;r.breakdown=true;s.audit.unshift({at:s.clock,event:"Vehicle breakdown",detail:id+(mission?" on "+mission:"")+"; "+(patient?"patient-care responsibility protected; crew-controlled transfer required":"replacement requested")});revise(s,"Breakdown of "+id);}
function scenario(name){let s=seed();s.scenario=name;
if(name==="Ambulance breakdown"||name==="Patient onboard breakdown"){
s.incidents=s.incidents.filter(i=>["INC-103","INC-106"].includes(i.id));const i=s.incidents.find(x=>x.id==="INC-103");i.zone="Madhurawada";i.status="Responding";
s.resources.forEach(r=>{if(r.dept==="medical"){r.mission=null;r.onboard=false;r.destination=null;r.status=["AMB-01","AMB-03","AMB-05","AMB-07"].includes(r.id)?"Available":"Unavailable"}});
const r=s.resources.find(x=>x.id==="AMB-03");r.zone="Madhurawada";r.status=name==="Patient onboard breakdown"?"Transporting":"En route";r.mission=i.id;r.onboard=name==="Patient onboard breakdown";r.destination="HOS-01";
s.resources.find(x=>x.id==="AMB-05").equipment="advanced";s.resources.find(x=>x.id==="AMB-05").zone="Madhurawada";
s.resources.find(x=>x.id==="AMB-01").zone="Dwaraka Nagar";s.resources.find(x=>x.id==="AMB-07").zone="Arilova";
revise(s,"Original dispatch");s.audit=[];breakdown(s,"AMB-03");
}else if(name==="One ambulance / critical arrival"){
s.incidents=s.incidents.filter(i=>i.id==="INC-106");s.resources.forEach(r=>{if(r.dept==="medical"){r.status=r.id==="AMB-01"?"En route":"Unavailable";r.mission=r.id==="AMB-01"?"INC-106":null;r.onboard=false}});s.resources.find(r=>r.id==="AMB-01").equipment="advanced";
revise(s,"Original minor injury");let critical=seed().incidents.find(i=>i.id==="INC-103");critical.zone="Maddilapalem";s.incidents.push(critical);revise(s,"New critical incident; existing mission protected");
}else if(name==="Hospital unavailable"){
revise(s,"Original plan");s.hospitals.find(h=>h.id==="HOS-01").available=false;revise(s,"DFA Hospital unavailable; alternate facility required");
}else if(name==="Resource shortage"){
revise(s,"Original plan");s.resources.forEach(r=>{if(r.status==="Available"&&r.dept==="medical")r.status="Unavailable"});revise(s,"Ambulance fleet shortage");
}else if(name==="Weight change"){
revise(s,"Default weights");s.weights=[15,60,15,10];revise(s,"Increased people-affected weighting");
}else revise(s,"Initial multi-incident optimization");
return s}
const api={zones,types,defaultWeights,labels,loc,dist,eta,parts,score,weightedScore,aiScore,safetyRule,effectiveScore,priority,seed,eligible,optimize,revise,findDiff,approve,breakdown,scenario,locked,receivingOptions,remainingDemand,checkDispatch,dispatch,trackingState,trackingStep};root.RescueEngine=api;if(typeof module!=="undefined")module.exports=api;
})(typeof globalThis!=="undefined"?globalThis:this);
