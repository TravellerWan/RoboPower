"use strict";
// 用发布包中的实际 iframe 和本地测试替身验证菜单、读板与另存。测试替身不代表已在客户端安装。
const fs=require("node:fs"), path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const {chromium}=require("playwright-core");
const {pathToFileURL}=require("node:url");
const {execFileSync}=require("node:child_process");
const out=path.resolve(".cache","qa","plugin");
const outputs=new Set();
const pkg=path.resolve(process.argv[2]||"docs/validation/robopower.eext");
fs.mkdirSync(out,{recursive:true});
function file(name) {
  return execFileSync(process.env.PYTHON||"python",["-c",
    "from zipfile import ZipFile;import sys;sys.stdout.buffer.write(ZipFile(sys.argv[1]).read(sys.argv[2]))",pkg,name],{maxBuffer:10<<20});
}
const manifest=JSON.parse(file("extension.json"));
const panel=file("iframe/index.html").toString();
const payload=JSON.parse(panel.split('<script id="payload" type="application/json">')[1].split("</script>")[0]);
const template=payload.cases["2000"];
const parts=process.env.ROBO_NATIVE_DATA?JSON.parse(fs.readFileSync(process.env.ROBO_NATIVE_DATA)):template.rows.map(row=>({
  id:"id_"+row.ref,ref:row.ref,mpn:row.manufacturer_part,code:row.supplier_part,footprint:template.footprints[row.ref],
  pads:template.pins[row.ref].map((net,i)=>({net,padNumber:String(i+1)}))
}));
const html=path.join(out,"index.html");
fs.writeFileSync(html,panel);
const pending=[];
const menu={eda:{sys_IFrame:{
  showIFrame:async id=>pending.length>0&&pending[0][3]===id,
  openIFrame:async(...args)=>{pending.push(args);return true;}
}}};
vm.runInNewContext(file("dist/index.js").toString(),menu);
const ids=new Set();
for(const area of Object.values(manifest.headerMenus)) {
  for(const item of area.flatMap(root=>[root,...root.menuItems])) {
    assert(!ids.has(item.id));ids.add(item.id);
    if(item.registerFn) assert.equal(typeof menu.edaEsbuildExportName[item.registerFn],"function");
  }
}
(async()=>{
  await menu.edaEsbuildExportName.openAssistant();
  await menu.edaEsbuildExportName.openAssistant();
  assert.equal(pending.length,1);
  assert.equal(pending[0][0],"/iframe/index.html");
  const browser=await chromium.launch({executablePath:process.env.EDGE_EXE||"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    headless:true,args:["--no-first-run","--disable-extensions","--disable-default-apps","--disable-background-networking","--disable-gpu","--renderer-process-limit=1"]});
  const errors=[];
  try {
    const page=await browser.newPage({viewport:{width:pending[0][1],height:pending[0][2]}});
    page.setDefaultTimeout(5000);
    page.on("pageerror",e=>{errors.push(e.message);console.error(e);});
    await page.route("**/*",r=>{if(r.request().url().startsWith("file:")) r.continue();else {errors.push(r.request().url());r.abort();}});
    await page.exposeFunction("readResource",name=>{
      assert.match(name,/^templates\/[24][01]{3}\.gz$/);
      return file(name).toString("base64");
    });
    await page.exposeFunction("storeOutput",(name,b64)=>{
      assert.match(name,/^RoboPower_\w+\.(csv|zip)$/);
      assert(!outputs.has(name),"同一操作重复保存 "+name);
      fs.writeFileSync(path.join(out,name),Buffer.from(b64,"base64"));
      outputs.add(name);
    });
    await page.addInitScript(({parts,csv})=>{
      const doc={uuid:"demo",tabId:"board",documentType:3,parentProjectUuid:"example"};
      window.fixture={parts,doc,selected:[],csv};
      const primitive=part=>({
        getState_Designator:()=>part.ref,getState_PrimitiveId:()=>part.id,getState_Pads:()=>part.pads,
        getState_ManufacturerId:()=>part.mpn,getState_SupplierId:()=>part.code,getState_Footprint:()=>({uuid:part.footprint})
      });
      window.eda={
        dmt_SelectControl:{getCurrentDocumentInfo:async()=>({...doc})},
        pcb_PrimitiveComponent:{getAll:async()=>fixture.parts.map(primitive)},
        pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:async()=>fixture.selected,
          doSelectPrimitives:async ids=>{fixture.selected=ids;return true;}},
        dmt_EditorControl:{zoomToSelectedPrimitives:async tab=>{fixture.zoom=tab;return true;}},
        sys_FileSystem:{
          openReadFileDialog:async()=>new File([fixture.csv],fixture.csv.trim().startsWith("{")?"can_j3.json":"can_flipped.csv"),
          getExtensionFile:async name=>new File([Uint8Array.from(atob(await readResource(name)),c=>c.charCodeAt(0))],"source.gz"),
          saveFile:async(blob,name)=>{
            const a=new FileReader();
            const data=await new Promise(resolve=>{a.onload=()=>resolve(a.result);a.readAsDataURL(blob);});
            await storeOutput(name,data.split(",")[1]);
          }
        }
      };
    },{parts,csv:fs.readFileSync("examples/can_flipped.csv","utf8")});
    const q=s=>page.locator(s);
    const act=async id=>{await q(id).click();await page.waitForFunction(()=>!document.querySelector("main").inert);};
    const snap=async name=>{
      await page.screenshot({path:path.join(out,name+".png")});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    };
    await page.goto(pathToFileURL(html).href);
    await q("#live").waitFor();
    assert.match(await q("#boardName").innerText(),/47.*118/);
    assert.equal(await q("#connector").inputValue(),"J8");
    assert.match(await q("#padList").innerText(),/CTRL5/);
    assert(await q("#builder").isVisible());
    await snap("pcb");
    await act("#locate");assert.equal(await page.evaluate(()=>fixture.zoom),"board");
    await act("#exportWire");assert.match(fs.readFileSync(path.join(out,"RoboPower_current.csv"),"utf8"),/CTRL5/);
    await act('[data-ref-port="J8"][data-choice="1"]');
    assert.match(await q("#changes").innerText(),/撤下 C474952/);
    await snap("swap");
    await act("#generate");
    assert(outputs.has("RoboPower_2100.zip"));
    assert.match(await q("#info").innerText(),/解压/);
    await act("#undoSockets");assert(!(await q("#changes").isVisible()));
    await q("#connector").selectOption("J3");
    await act("#cable");assert.equal(await q(".conflict").count(),2);
    assert.match(await q("#issues").innerText(),/CAN H\/L/);
    await snap("can");
    await page.evaluate(data=>{fixture.csv=data;},fs.readFileSync("examples/can_j3.json","utf8"));
    await act("#cable");assert.match(await q("#issues").innerText(),/定义一致/);
    assert.equal(await q(".conflict").count(),0);
    await act("#settings summary");await q("#dc").fill("2.7");assert(await q("#generate").isDisabled());
    await q("#dc").fill("1");await q("#vin").fill("24");await q("#hand").fill("F0");assert(await q("#generate").isDisabled());
    await q("#hand").fill("C1");assert.match(await q("#groupCount").textContent(),/29.*12.*6/);
    await act("#allXh");await act("#generate");
    await q("#mode").selectOption("4");await act("#allXh");await act("#generate");
    await q("#mode").selectOption("plan");await act("#generate");
    for(const name of ["2111","4111","plan"]) assert(outputs.has("RoboPower_"+name+".zip"),name);
    await q("#mode").selectOption("2");
    await page.evaluate(()=>fixture.doc.tabId="other");
    await act("#locate");assert.match(await q("#info").innerText(),/已变化/);
    await act("#generate");assert.match(await q("#info").innerText(),/已变化/);
    await page.evaluate(()=>fixture.parts.find(p=>p.ref==="J8").pads[0].net="<b>VBUS</b>");
    await act("#refresh");assert(!(await q("#builder").isVisible()));
    await q("#connector").selectOption("J8");
    assert.match(await q("#padList").innerText(),/<b>VBUS<\/b>/);
    await snap("external");
    await page.evaluate(()=>fixture.doc.documentType=1);await act("#refresh");
    assert(!(await q("#live").isVisible()));assert(await q("#builder").isVisible());
    await page.setViewportSize({width:320,height:512});await act("#allXh");await snap("small");
    await page.evaluate(()=>{fixture.doc.documentType=3;fixture.parts.push(fixture.parts[0]);});
    await act("#refresh");assert.match(await q("#info").innerText(),/位号/);
    assert(!(await q("#live").isVisible()));
    assert.deepEqual(errors,[]);
    assert.equal(outputs.size,5);
    execFileSync(process.env.PYTHON||"python",["tests/check_extension_output.py",pkg,out],{stdio:"inherit"});
    console.log("EXTENSION UI PASS",parts.length,"位号，读板、定位、换座、核线、生成、切换工程与重复位号");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
