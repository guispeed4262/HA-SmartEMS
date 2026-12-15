const fs=require("fs"),assert=require("node:assert/strict");
const read=name=>fs.readFileSync("custom_components/smartems/frontend/"+name,"utf8");
let downloaded;
class HTMLElement {
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.dataset={};this.selectedIndex=0}
 append(...nodes){this.children.push(...nodes)}
 prepend(...nodes){this.children.unshift(...nodes)}
 replaceChildren(...nodes){this.children=nodes}
 getContext(){return {beginPath(){},moveTo(){},lineTo(){},stroke(){}}}
 click(){if(this.tag==="a")downloaded=this.download;else this.onclick()}
 querySelectorAll(){return []}
 all(){return [this,...this.children.flatMap(n=>n.all())]}
}
const document={createElement:t=>new HTMLElement(t)};
const customElements={get:()=>true};
eval(read("energy8.js").replaceAll("export function","function")+"\nconst sessionBoard=sessions;\n"+read("smartems-panel.js").replace(/^import .*$/gm,"")+ `
const el=new SmartEMSPanel(), box=new HTMLElement();
el.$=()=>box;el.shadowRoot=new HTMLElement();
el._hass={states:{},config:{time_zone:"Europe/Brussels"}};
const t="2026-03-20T08:00:00Z";
el.loadedDate="2026-03-20";
el.data={today:el.loadedDate,zone:"Europe/Brussels",control:{message:"Simulation"},live:{},sources:{},
 ledger:{comparisons:[],sessions:[{start:t,end:t,energy:2,curve:[[t,2300]]}]},
 projection:{strategy:"native",trace:[{time:t,hours:1,known:false}],costs:{native:{cost:1}},calibration:{},departure:t}};
el.showPage("plan");
assert.ok(box.all().some(n=>n.textContent?.includes?.("Projection 48 h")));
el.showPage("ev");
assert.equal(box.all().filter(n=>n.tag==="canvas").length,1);
box.all().find(n=>n.tag==="button").click();
assert.equal(downloaded,"smartems-sessions.csv");
for(const k of ["puissance","etat_evse","session"])el._hass.states["sensor.test_connector_1_"+k]={state:"1",attributes:{}};
el.showPage("ev");
assert.ok(box.all().some(n=>n.textContent==="Dernière session"));
console.log("OK · rendu logique du plan et EV, courbe, export, connecteur");
`);
