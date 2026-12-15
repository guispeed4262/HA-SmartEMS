const node = (tag,text) => {
  const el=document.createElement(tag);
  if(text!=null) el.textContent=text;
  return el;
};
const n = (v,unit="") => Number.isFinite(v) ? v.toLocaleString("fr-BE",{maximumFractionDigits:3})+" "+unit : "—";
const time = (v,zone) => new Date(v).toLocaleString("fr-BE",{timeZone:zone,day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
const names={native:"Autoconsommation",none:"Sans batterie",reserve:"Réserve HP"};
function table(title,head,rows){
  const card=node("article");
  card.style.cssText="grid-column:1/-1;min-width:0;overflow:auto;max-height:520px;padding:16px;background:var(--card-background-color);border-radius:16px";
  card.append(node("h3",title));
  const table=node("table");
  table.style.cssText="width:100%;white-space:nowrap";
  for(const [i,row] of [head,...rows].entries()){
    const tr=node("tr");
    for(const text of row){
      const cell=node(i?"td":"th",text);
      cell.style.padding="8px";
      tr.append(cell);
    }
    table.append(tr);
  }
  card.append(table);
  return card;
}
function csv(rows,filename){
  const text=rows.map(row=>row.map(v=>'"'+String(v??"").replaceAll('"','""')+'"').join(";")).join("\r\n");
  const url=URL.createObjectURL(new Blob(["\ufeff"+text],{type:"text/csv;charset=utf-8"}));
  const link=node("a"); link.href=url; link.download=filename; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}

export function sessions(data){
  const list=data.ledger.sessions;
  const keys=["start","end","energy","solar","battery","peak","offpeak","unattributed_kwh","estimated_cost","reimbursement","net"];
  const head=["Début","Dernier relevé","kWh","PV","Batterie","HP","HC","Inconnu","Coût partiel €","Remboursé €","Solde €"];
  const card=table("Sessions mesurées · jusqu’à la date choisie",head,list.map(s=>keys.map((k,i)=>i<2?time(s[k],data.zone):n(s[k]))));
  const btn=node("button","Exporter en CSV");
  btn.onclick=()=>csv([head,...list.map(s=>keys.map(k=>s[k]))],"smartems-sessions.csv");
  card.prepend(btn);
  const choices=list.filter(s=>s.curve.length);
  if(!choices.length){
    card.append(node("p","Aucune courbe pour cette journée."));
    return card;
  }
  const select=node("select");
  for(const s of choices) select.append(node("option",time(s.start,data.zone)));
  const graph=node("div");
  function plot(){
    const points=choices[Math.max(0,select.selectedIndex)].curve;
    const max=Math.max(1,...points.map(p=>p[1]));
    const begin=Date.parse(points[0][0]), span=Math.max(1,Date.parse(points.at(-1)[0])-begin);
    const canvas=node("canvas"); canvas.width=900; canvas.height=170; canvas.style.width="100%";
    const ctx=canvas.getContext("2d");
    ctx.strokeStyle="#099c94"; ctx.lineWidth=3; ctx.beginPath(); ctx.moveTo(0,165);
    for(const [t,p] of points) ctx.lineTo(3+894*(Date.parse(t)-begin)/span,165-p/max*155);
    ctx.stroke();
    graph.replaceChildren(node("p",time(points[0][0],data.zone)+" → "+time(points.at(-1)[0],data.zone)+" · pointe "+n(max,"W")),canvas);
  }
  select.onchange=plot;
  card.prepend(node("span"," Courbe du jour "),select,graph);
  plot();
  return card;
}

export function renderPlan(panel){
  const {projection:p,ledger:l,control:c,zone,live}=panel.data;
  const box=panel.$("huawei");
  const nav=node("article");
  nav.style.gridColumn="1/-1";
  const date=node("input");date.type="date";date.value=panel.loadedDate;date.max=panel.data.today;
  date.onchange=()=>{if(date.value){panel.$("date").value=date.value;panel.load();}};
  nav.append(node("h3",(c.armed?"Pilotage armé":"Simulation")+" · "+c.message),
    node("p",(live.missing_inputs||[]).join(" · ")),node("span","Rejeu historique du "),date);
  box.replaceChildren(nav);
  const cmd=live.command;
  if(cmd) box.append(table("Consignes calculées · maintenant",["EV","Décharge max.","Charge réseau","Réserve","Stratégie"],
    [[n(cmd.ev_a,"A"),n(cmd.discharge_w,"W"),n(cmd.grid_w,"W"),n(cmd.target_soc,"%"),names[cmd.strategy]]]));
  if(p.trace){
    const missing=p.trace.filter(s=>!s.known).reduce((acc,r)=>acc+r.hours,0);
    box.append(table("Projection 48 h · "+names[p.strategy],["Scénario","Coût €","Avec énergie résiduelle €","Pertes kWh","Cycles"],
      Object.entries(p.costs).map(([k,r])=>[names[k],n(r.cost),n(r.adjusted),n(r.losses),n(r.cycles)])),
      table("Prévisions corrigées · 30 derniers jours",["Modèle","Jours","Coefficient","Erreur moyenne absolue kWh","Poids"],
      Object.entries(p.calibration).map(([k,r])=>[k,r.days,n(r.factor),n(r.mae),n(100*r.weight,"%")])));
    const rows=p.trace.map(s=>[time(s.time,zone),s.peak?"HP":"HC",s.known?n(s.pv):"ND → 0",n(s.load),n(s.ev),n(s.soc,"%"),n(s.target,"%"),n(s.grid_charge),n(s.export),s.full?"Pleine":""]);
    const card=table("Plan horaire · énergie en kWh",["Début","Tarif","PV","Maison","EV","SOC final","Réserve","Charge réseau","Injection","Saturation"],rows);
    card.prepend(node("p",n(missing,"h")+" sans prévision · profil maison disponible pour "+p.history_hours+"/24 h · manque prévu au départ du "+time(p.departure,zone)+" : "+n(p.shortfall,"kWh")));
    box.append(card);
  }
  box.append(table("Batterie · historique disponible à la date choisie",["Durée","Charge","Décharge","Pertes estimées","Cycles équiv.","Budget cycles utilisé","Gain estimé","Investissement récupéré"],
    [[n(l.minutes/60,"h"),n(l.in_kwh,"kWh"),n(l.out_kwh,"kWh"),n(l.loss,"kWh"),n(l.cycles),n(l.wear,"%"),n(l.value,"€"),n(l.roi,"%")]]),
    table("Rejeu du jour · même SOC initial minimum",["Capacité","Puissance","Stratégie","Coût","Gain vs sans batterie","Pertes","Cycles"],
      l.comparisons.map(r=>[n(r.size,"kWh"),n(r.power,"kW"),names[r.mode],n(r.cost,"€"),n(r.saving,"€"),n(r.losses,"kWh"),n(r.cycles)])));
}
