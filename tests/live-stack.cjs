const {chromium} = require("../work/frontend-smoke/node_modules/playwright-core");
const assert = require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({executablePath:"C:/Program Files/Google/Chrome/Application/chrome.exe"});
 const page=await browser.newPage({viewport:{width:1440,height:980}});
 try {
 page.setDefaultTimeout(30000);
 const errors=[];
 page.on("pageerror",e=>errors.push(e.message));
 page.on("response",r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname)});
 const base="http://127.0.0.1:3001";
 const click=async name=>page.getByRole("button",{name,exact:true}).click();
 await page.goto(base+"/login");
 await page.locator("#email").fill("demo.procurement_manager@example.com");
 await page.locator("#password").fill(process.env.TEST_LOGIN);
 await page.locator('button[type=submit]').click();
 await page.waitForURL(base+"/");
 await page.goto(base+"/agent-activity");
 await click("Test Groq");
 await page.getByText("Groq returned a valid completion.").waitFor();
 console.log("Groq probe passed");
 await page.goto(base+"/documents");
 async function add(kind,title,scope,text,allow){
  await click("Add document");
  await page.getByLabel("Supplier scope").selectOption(scope);
  if(!scope) await page.getByLabel("Synthetic policies").check();
  await page.getByLabel("Document type").selectOption(kind);
  await page.getByLabel("Document title").fill(title);
  await page.locator("input[type=file]").setInputFiles({name:"fixture.txt",mimeType:"text/plain",buffer:Buffer.from(text)});
  if(allow) await page.getByLabel(/Allow matching/).check();
  await click("Index document");
  await page.getByText(/Document indexed/).waitFor();
 }
 await add("policy","Synthetic purchasing policy","","Procurement policy. Price negotiation requires buyer approval before a purchase order is issued.",true);
 await add("contract","Synthetic North contract","1","Supplier contract. Confirm the delivery schedule and receiving warehouse in writing.",false);
 await add("agreement","Synthetic North delivery agreement","1","Delivery agreement. For a shipment delay the supplier must notify the buyer within 48 hours of discovery.",true);
 await page.getByRole("textbox",{name:"Question",exact:true}).fill("How soon must the supplier notify the buyer about a shipment delay?");
 await page.getByLabel(/Send my question/).check();
 await click("Search");
 await page.locator(".doc-sources").waitFor();
 await page.getByText("Groq answer").waitFor();
 console.log("Groq answer with document sources");
 function job(name, captures, notices) {
   const result = require("node:child_process").spawnSync(process.env.SG_PYTHON,
     ["-c","from automation.n8n_local import run,WORKFLOWS;import sys;run('execute','--id='+WORKFLOWS[sys.argv[1]],'--rawOutput')",name],
     {encoding:"utf8",timeout:150000,windowsHide:true});
   const data = result.stdout || "";
   if(result.status!==0 || !data.includes('"captured": '+captures) || !data.includes('"notified": '+notices)){
     throw new Error("Unexpected n8n result for "+name);
   }
   console.log("n8n", name, "captured", captures, "notified", notices);
 }
 job("intake",2,0);
 job("intake",0,0);
 await page.goto(base+"/orders");
 await click("SYN-PO-001");
 await click("Review schedule");
 await page.locator(".po-review summary").filter({hasText:"Synthetic North contract"}).waitFor();
 await page.goto(base+"/disruptions");
 await page.locator(".doc-sources summary").filter({hasText:"Synthetic North delivery agreement"}).click();
 await click("Run analysis");
 await page.getByRole("button",{name:"Approve recommendation"}).waitFor();
 await page.locator(".doc-sources summary").filter({hasText:"Synthetic North delivery agreement"}).click();
 assert.equal(await page.locator(".ds-detail article small").filter({hasText:"Groq"}).count(),2);
 console.log("Both LangGraph advice steps used Groq");
 job("notify",0,0);
 await click("Approve recommendation");
 await page.getByText(/Buyer decision · approved/).waitFor();
 job("notify",0,1);
 job("notify",0,0);
 await page.getByText("Find alternative suppliers").click();
 await page.getByRole("combobox",{name:"Product"}).selectOption("1");
 await click("Compare suppliers");
 await click("Negotiate with Synthetic River");
 await page.locator(".doc-sources summary").filter({hasText:"Synthetic purchasing policy"}).click();
 assert.equal(await page.locator(".doc-sources summary").count(),1);
 await page.getByText("Buyer guidance · Groq").waitFor();
 console.log("Procurement and Groq negotiation verified");
 await page.goto(base+"/agent-activity");
 await page.getByText("Recent notifications (1)").click();
 await page.getByText("PostgreSQL", {exact:true}).waitFor();
 assert.equal(await page.getByText(/Last success/).count(),2);
 await page.getByText(/approved by user/).waitFor();
 await page.screenshot({path:"outputs/live-stack.png",fullPage:true});
 await page.goto(base+"/analytics");
 await page.getByText("USD 403.64").waitFor();
 await page.getByText("4 synthetic",{exact:true}).waitFor();
 await page.screenshot({path:"work/pg-analytics.png",fullPage:true});
 await page.getByLabel("Record source").selectOption("operational");
 await page.getByText("No open orders").waitFor();
 assert.equal(await page.getByText("No matching records").count(),6);
 await page.getByLabel("Record source").selectOption("synthetic");
 await page.getByText("USD 403.64").waitFor();
 await page.locator('a[href*="section=orders"]').click();
 await page.getByText("SYN-PO-001").waitFor();
 assert.equal(await page.getByLabel("Record source").inputValue(),"synthetic");
 await page.screenshot({path:"work/pg-reports.png",fullPage:true});
 await page.getByLabel("Search report").fill("001");
 const download=page.waitForEvent("download");
 await click("Download CSV (1)");
 const csv=require("fs").readFileSync(await (await download).path(),"utf8");
 assert(csv.includes("353.6400")&&csv.includes("Synthetic")&&!csv.includes("SYN-PO-002"));
 for(const [section,n] of Object.entries({suppliers:5,inventory:3,disruptions:2,negotiations:1,"agent-activity":4})){
   await page.getByLabel("Report",{exact:true}).selectOption(section);
   await page.getByRole("button",{name:"Download CSV ("+n+")"}).waitFor();
   assert.equal(await page.locator("tbody tr").count(),n);
 }
 await page.setViewportSize({width:390,height:844});
 await page.screenshot({path:"work/pg-activity-mobile.png",fullPage:true});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.route("**/api/catalog/reports?*",r=>r.fulfill({status:503,json:{detail:"Test unavailable"}}),{times:1});
 await click("Refresh");
 await page.getByRole("alert").filter({hasText:"Test unavailable"}).waitFor();
 await click("Refresh");
 await page.locator("tbody").waitFor();
 assert.deepEqual(errors,[]);
 console.log("PASS analysis, negotiation, analytics, source filter, drilldown, CSV, six reports, mobile, retry");
 } catch(e){await page.screenshot({path:"work/live-debug.png",fullPage:true});throw e}
 finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
