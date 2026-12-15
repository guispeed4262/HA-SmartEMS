// Run from the repository root with Playwright and Chromium.
const { chromium }=require("playwright");
const fs=require("fs");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM || chromium.executablePath(),args:["--no-sandbox"]});
 try {
 const page=await browser.newPage();
 const errors=[];
 page.on("pageerror",err=>errors.push(err.message));
 const read=f=>fs.readFileSync("custom_components/smartems/frontend/"+f,"utf8");
 await page.setContent("<html><body></body></html>");
 await page.addScriptTag({content:read("energy8.js").replaceAll("export function","function")+"\nconst sessionBoard=sessions;\n"+read("smartems-panel.js").replace(/^import .*$/gm,"")});
 await page.evaluate(()=>{
   const el=document.createElement("smartems-panel");
   document.body.append(el);
   el._hass={states:{},config:{time_zone:"Europe/Brussels"}};
   const t="2026-03-20T08:00:00Z";
   el.loadedDate="2026-03-20";
   el.data={today:el.loadedDate,zone:"Europe/Brussels",control:{message:"Simulation"},live:{},sources:{},
     ledger:{comparisons:[],sessions:[{start:t,end:t,energy:2,curve:[[t,2300]]}]},
     projection:{strategy:"native",trace:[{time:t,hours:1,known:false}],costs:{native:{cost:1}},calibration:{},departure:t}};
   el.$("view-navigation").hidden=false;
   el.showPage("plan");
 });
 assert.match(await page.locator("#huawei").innerText(),/Projection 48 h/);
 await page.locator('[data-page="ev"]').click();
 assert.equal(await page.locator("canvas").count(),1);
 const download=page.waitForEvent("download",{timeout:3000});
 await page.getByText("Exporter en CSV",{exact:true}).click();
 const file=await download;
 assert.match(fs.readFileSync(await file.path(),"utf8"),/2026-03-20T08:00:00Z/);
 await page.setViewportSize({width:390,height:850});
 await page.locator('[data-page="plan"]').click();
 assert.match(await page.locator("#huawei").innerText(),/Rejeu du jour/);
 assert.deepEqual(errors,[]);
 console.log("OK · Plan, EV, courbe, export CSV, navigation mobile");
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
