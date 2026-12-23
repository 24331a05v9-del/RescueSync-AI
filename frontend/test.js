const assert=require('node:assert/strict');const E=require('./engine');
for (const n of ["Overview","Ambulance breakdown","Patient onboard breakdown","One ambulance / critical arrival","Hospital unavailable","Resource shortage","Weight change"]){
 const s=E.scenario(n);assert.equal(new Set(s.plan.map(p=>p.resource)).size,s.plan.length);
 for(const p of s.plan.filter(p=>p.status==="Recommended"))assert(E.eligible(s.resources.find(r=>r.id===p.resource),s.incidents.find(i=>i.id===p.incident),p.dept));
 console.log("PASS "+n);
}
const b=E.scenario("Ambulance breakdown");assert(b.plan.some(p=>p.incident==="INC-103"&&p.resource==="AMB-05"));assert(!b.plan.some(p=>p.resource==="AMB-03"));
const p=E.scenario("Patient onboard breakdown");assert.equal(p.resources.find(r=>r.id==="AMB-03").status,"Transfer pending");
const h=E.scenario("Hospital unavailable");assert(h.plan.filter(p=>p.status==="Recommended").every(p=>p.hospital!=="HOS-01"));
console.log("PASS Breakdown replacement, protected patient, alternate hospital");

const manual=E.scenario("Overview"), i=manual.incidents.find(x=>x.id==="INC-101");
const r=manual.resources.find(x=>E.eligible(x,i,"medical"));
const hospital=E.receivingOptions(manual,i)[0];
assert(r&&hospital);
assert(E.dispatch(manual,i.id,r.id,hospital.id,{manual:true,dispatcher:"Central"}).ok);
assert.equal(r.mission,i.id);assert.equal(r.status,"En route");
assert.equal(E.dispatch(manual,"INC-103",r.id,null,{manual:true}).ok,false);
assert.equal(E.checkDispatch(manual,"INC-101","AMB-06",hospital.id).ok,false);
assert.equal(E.checkDispatch(manual,"INC-106","AMB-05",null).ok,false); // demand already protected
const transfer=E.scenario("Patient onboard breakdown");
const replacement=transfer.plan.find(x=>x.incident==="INC-103"&&x.status==="Recommended");
assert(replacement);
assert.equal(E.dispatch(transfer,replacement.incident,replacement.resource,replacement.hospital,{manual:true}).ok,false);
assert(E.dispatch(transfer,replacement.incident,replacement.resource,replacement.hospital,{manual:true,transferConfirmed:true,dispatcher:"Medical"}).ok);
assert.equal(transfer.resources.find(x=>x.id==="AMB-03").replacement,replacement.resource);
assert.equal(transfer.resources.find(x=>x.id==="AMB-03").status,"Transfer pending");
const tracking=E.scenario("Overview"),unit=tracking.resources.find(x=>x.id==="AMB-01");
const before=E.trackingState(tracking,unit);E.trackingStep(tracking,1);const after=E.trackingState(tracking,unit);
assert(after.progress>before.progress);assert.notDeepEqual([after.lat,after.lng],[before.lat,before.lng]);assert.equal(unit.status,"En route");
E.trackingStep(tracking,100);assert(E.trackingState(tracking,unit).arrived);assert.equal(unit.status,"En route");
const stopped=E.trackingState(tracking,unit);E.breakdown(tracking,unit.id);assert.equal(E.trackingState(tracking,unit).lat,stopped.lat);
console.log("PASS Manual allocation, double-book prevention, protected transfer, live playback, mission-state protection");
