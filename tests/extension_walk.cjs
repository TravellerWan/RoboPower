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
  assert(pending[0][4].title.endsWith(manifest.version),"浮窗标题应与实际安装版本相同");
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
      const callbacks={};
      const preselected=parts.find(p=>p.ref===sessionStorage.getItem("reopenWith"));
      window.fixture={parts,doc,selected:preselected?[preselected.id]:[],csv,callbacks};
      const events=name=>({
        isEventListenerAlreadyExist:id=>!!callbacks[id],removeEventListener:id=>delete callbacks[id],
        [name]:(id,type,callback)=>{callbacks[id]=callback;}
      });
      const primitive=part=>({
        getState_Designator:()=>part.ref,getState_PrimitiveId:()=>part.id,getState_Pads:()=>part.pads,
        getState_ManufacturerId:()=>part.mpn,getState_SupplierId:()=>part.code,getState_Footprint:()=>({uuid:part.footprint})
      });
      window.eda={
        pcb_Event:events("addMouseEventListener"),dmt_Event:events("addEditorTabEventListener"),
        dmt_SelectControl:{getCurrentDocumentInfo:async()=>({...doc})},
        pcb_PrimitiveComponent:{getAll:async()=>{fixture.fullReads=(fixture.fullReads||0)+1;return fixture.parts.map(primitive);}},
        pcb_SelectControl:{getAllSelectedPrimitives_PrimitiveId:async()=>{
          fixture.probes=(fixture.probes||0)+1;
          if(fixture.failSelection) throw Error("模拟选中集不可用");
          return fixture.selected;
        },
          doSelectPrimitives:async ids=>{fixture.selected=ids;return true;}},
        dmt_EditorControl:{zoomToSelectedPrimitives:async tab=>{fixture.zoom=tab;return true;}},
        sys_FileSystem:{
          openReadFileDialog:async()=>fixture.cancel?undefined:new File([fixture.csv],fixture.csv.trim().startsWith("{")?"can_j3.json":"can_flipped.csv"),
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
    const here=async id=>assert(await q(id).isVisible(),id+" 应当可见");
    const fit=async()=>{
      const sizes=await page.evaluate(()=>{
        const m=document.querySelector("main");
        return [m.scrollWidth-m.clientWidth,m.scrollHeight-m.clientHeight];
      });
      assert(sizes[0]<=1&&sizes[1]<=1,"默认窗口超出 "+sizes);
    };
    const search=async key=>{
      await act("#connector");
      await q("#search").fill(key);
      await q("#search").press("Enter");
    };
    const paste=async text=>{
      await q("[data-signal='0']").evaluate((input,text)=>{
        const data=new DataTransfer();data.setData("text/plain",text);
        input.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,cancelable:true,bubbles:true}));
      },text);
      await page.waitForFunction(()=>!document.querySelector("main").inert);
    };
    const drop=async text=>{
      await page.evaluate(text=>{
        const data=new DataTransfer();
        data.items.add(new File([text],"wire.csv"));
        document.dispatchEvent(new DragEvent("drop",{dataTransfer:data,bubbles:true,cancelable:true}));
      },text);
      await page.waitForFunction(()=>!document.querySelector("main").inert);
    };
    const boardSelect=async ref=>page.evaluate(ref=>{
      fixture.selected=[fixture.parts.find(r=>r.ref===ref).id];
      fixture.callbacks["robopower_select"]("selected",[]);
    },ref);
    assert.match(await q("#boardName").innerText(),/47.*118/);
    assert.match(await q("#connector").innerText(),/J8/);
    assert.match(await q("#padList").innerText(),/CTRL5/);
    assert.equal(await q("#builder").isVisible(),false);
    await fit();await snap("pcb");
    await act("#locate");assert.equal(await page.evaluate(()=>fixture.zoom),"board");
    await act("#exportWire");assert(outputs.has("RoboPower_current.csv"));
    await act('[data-swap="1"]');
    assert.match(await q("#swapResult").innerText(),/撤下 C474952/);
    await snap("swap");
    await act("#generate");
    assert(outputs.has("RoboPower_2100.zip"));assert.match(await q("#info").innerText(),/解压/);
    await act("#undo");await here("#cable");assert(!(await q("#swapResult").isVisible()));
    await boardSelect("J3");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J3"));
    await fit();await snap("motor");
    await act("#tryCan");await fit();await snap("demo");
    assert.equal(await q(".conflict").count(),2);await act("#demoSwitch");
    assert.match(await q("#issues").innerText(),/演示.*定义一致/);
    await act("#clearWire");await here("[data-signal='0']");
    await paste("VCC\nGND\nCAN_H\nCAN_L");
    assert.equal(await q(".conflict").count(),2);await snap("manual");
    await q("[data-signal='2']").fill("CAN_L");
    assert.equal(await q("#issues").isVisible(),false);
    await q("[data-signal='3']").fill("CAN_H");
    await q("[data-signal='3']").press("Enter");
    await q("#issues.ok").waitFor();
    await act("#back");await act("#cable");
    assert.equal(await q("[data-signal='3']").inputValue(),"CAN_H");
    await act("#sample");assert(outputs.has("RoboPower_J3_blank.csv"));
    await act("#loadCable");assert.equal(await q(".conflict").count(),2);
    assert.match(await q("#issues").innerText(),/CAN H\/L/);
    await snap("can");
    await page.evaluate(()=>fixture.cancel=true);await act("#loadCable");
    assert.equal(await q(".conflict").count(),2);
    await page.evaluate(data=>{fixture.cancel=false;fixture.csv=data;},fs.readFileSync("examples/can_j3.json","utf8"));
    await act("#loadCable");assert.match(await q("#issues").innerText(),/定义一致/);
    assert.equal(await q(".conflict").count(),0);
    await act("#back");await act('[data-jump="J8"]');
    await drop(fs.readFileSync("examples/can_flipped.csv","utf8"));
    await here("#acceptMap");assert.match(await q("#connector").innerText(),/J8/);
    await act("#acceptMap");assert.equal(await q(".conflict").count(),2);
    await drop(fs.readFileSync("examples/harness.json","utf8"));
    assert.match(await q("#issues").innerText(),/定义一致/);
    await act("#back");await search("5V");assert.match(await q("#connector").innerText(),/J8/);
    await act("#follow");await boardSelect("J7");await page.waitForTimeout(220);
    assert.match(await q("#connector").innerText(),/J8/);
    await act("#follow");assert.match(await q("#connector").innerText(),/J7/);
    // 命令行等程序化选择可能完全不触发鼠标事件，即使监听注册成功。
    await page.evaluate(()=>fixture.selected=[fixture.parts.find(x=>x.ref==="J8").id]);
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J8"),null,{timeout:3500});
    await act('[data-jump="J4"]');
    await page.waitForTimeout(1700);
    assert.match(await q("#connector").innerText(),/J4/,"相同的旧选中集不能覆盖手动切换");
    await boardSelect("J7");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J7"));
    await page.keyboard.press("/");await q("#search").fill("CAN");await snap("search");
    await page.keyboard.press("Escape");await act("#theme");await act('[data-jump="J3"]');
    await snap("dark");await act("#theme");
    await act("#buildTab");await fit();await snap("template");
    await q("#dc").fill("2.7");assert(await q("#generate").isDisabled());
    await snap("limit");
    await q("#dc").fill("1");await q("#vin").fill("20");
    assert.match(await q("#reviewNote").innerText(),/低于 24/);
    await q("#vin").fill("24");
    await act("#groupCount");await snap("assembly");
    assert(await q('[data-part="F0"]').isDisabled());
    await q("#partSearch").fill("C28233");
    await act('[data-part="C1"]');await snap("hand");
    await act("#finish");assert.match(await q("#groupCount").textContent(),/29.*12.*6/);
    await act('[data-ref-port="J8"][data-choice="1"]');
    await act("#undoSockets");assert(!(await q("#changes").isVisible()));
    await act("#allXh");await act("#generate");
    await act('[data-mode="4"]');await act("#allXh");await act("#generate");
    await act('[data-mode="plan"]');await act("#generate");
    for(const name of ["2111","4111","plan"]) assert(outputs.has("RoboPower_"+name+".zip"),name);
    await act('[data-mode="2"]');
    assert.equal(await q('[data-ref-port="J8"][data-choice="1"]').getAttribute("aria-pressed"),"true");
    await page.evaluate(()=>fixture.doc.tabId="other");
    await act("#generate");assert.match(await q("#info").innerText(),/已变化/);
    await act("#boardTab");assert(await q("#locate").isDisabled());
    await page.evaluate(()=>fixture.parts.find(p=>p.ref==="J8").pads[0].net="<b>VBUS</b>");
    await act("#refresh");assert(!(await q("#builder").isVisible()));
    await search("J8");assert.match(await q("#padList").innerText(),/<b>VBUS<\/b>/);
    assert(!(await q("#swap").isVisible()));await snap("external");
    await page.evaluate(()=>{fixture.doc.documentType=1;fixture.callbacks["robopower_tab"]("toggle");});
    await q("#empty").waitFor();await act("#newDesign");await here("#builder");
    for(const [width,height] of [[320,512],[360,480],[390,580],[460,608],[768,720]]) {
      await page.setViewportSize({width,height});await snap("size-"+width);
      const overflow=await page.evaluate(()=>document.querySelector("main").scrollWidth-document.querySelector("main").clientWidth);
      assert(overflow<=1, "横向溢出 "+width);
    }
    await page.evaluate(()=>{
      fixture.doc.documentType=3;fixture.selected=[];
      delete eda.pcb_Event;delete eda.dmt_Event;
    });
    await act("#refresh");await here("#follow");
    const watchId=async ref=>page.evaluate(ref=>fixture.selected=[fixture.parts.find(x=>x.ref===ref).id],ref);
    const fullReads=()=>page.evaluate(()=>fixture.fullReads);
    const probes=()=>page.evaluate(()=>fixture.probes);
    const initialReads=await fullReads();
    await watchId("J3");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J3"));
    assert.equal(await fullReads(),initialReads+1);
    await page.waitForTimeout(900);
    assert.equal(await fullReads(),initialReads+1,"没有换器件时不应重读整块板");
    await act("#cable");
    const beforePause=await probes();
    await watchId("J4");await page.waitForTimeout(950);
    assert.equal(await probes(),beforePause,"核线时不应轮询选中集");
    assert.match(await q("#wireTitle").innerText(),/J3/);
    await act("#back");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J4"));
    await act("#follow");await watchId("J7");await page.waitForTimeout(900);
    assert.match(await q("#connector").innerText(),/J4/);
    await act("#follow");assert.match(await q("#connector").innerText(),/J7/);
    await page.evaluate(()=>fixture.failSelection=true);
    await page.waitForFunction(()=>document.getElementById("follow").getAttribute("aria-pressed")==="false");
    assert.match(await q("#info").innerText(),/暂时不可用/);
    await page.evaluate(()=>fixture.failSelection=false);
    await act("#follow");
    await page.evaluate(()=>fixture.doc.tabId="changed-again");
    await page.waitForFunction(()=>document.getElementById("locate").disabled);
    assert.match(await q("#info").innerText(),/切换文档/);
    await page.evaluate(()=>{fixture.parts.push(fixture.parts[0]);});
    await act("#refresh");assert.match(await q("#info").innerText(),/位号/);
    assert(await q("#locate").isDisabled());
    await page.evaluate(()=>window.dispatchEvent(new Event("pagehide")));
    assert.equal(await page.evaluate(()=>Object.keys(fixture.callbacks).length),0);
    // 恢复已选定 J3 的副本。模拟窗口重新载入时，选中集比浮窗更早就绪。
    await page.evaluate(()=>sessionStorage.setItem("reopenWith","J3"));
    await page.setViewportSize({width:pending[0][1],height:pending[0][2]});
    await page.reload();await q("#live").waitFor();
    assert((await page.title()).endsWith(manifest.version));
    assert.match(await q("#connector").innerText(),/J3/);
    assert.equal(await page.evaluate(()=>Object.keys(fixture.callbacks).length),2);
    await act("#cable");
    await q('[data-signal="2"]').fill("CAN_L");
    const locked=await probes();
    await boardSelect("J4");
    await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
    await page.waitForTimeout(1450);
    assert.equal(await probes(),locked,"核线时，监听事件和回到窗口都不应触发自动读取");
    assert.match(await q("#wireTitle").innerText(),/J3/);
    assert.equal(await q('[data-signal="2"]').inputValue(),"CAN_L");
    await act("#back");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J4"));
    await act('[data-jump="J3"]');await act("#cable");
    assert.equal(await q('[data-signal="2"]').inputValue(),"CAN_L","再次核对 J3 应保留原输入");
    await act("#back");
    await act("#follow");await watchId("J8");
    await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
    await page.waitForTimeout(300);
    assert.match(await q("#connector").innerText(),/J3/);
    await act("#follow");assert.match(await q("#connector").innerText(),/J8/);
    await act('[data-swap="1"]');
    const preview=await probes();
    await boardSelect("J7");await page.waitForTimeout(1450);
    assert.equal(await probes(),preview,"换座预览时不得自动切走接口");
    await here("#swapResult");
    assert.match(await q("#connector").innerText(),/J8/);
    await act("#undo");
    await page.waitForFunction(()=>document.getElementById("connector").innerText.includes("J7"));
    await page.evaluate(()=>window.dispatchEvent(new Event("pagehide")));
    assert.equal(await page.evaluate(()=>Object.keys(fixture.callbacks).length),0);
    assert.deepEqual(errors,[]);
    assert.equal(outputs.size,6);
    execFileSync(process.env.PYTHON||"python",["tests/check_extension_output.py",pkg,out],{stdio:"inherit"});
    console.log("EXTENSION UI PASS",parts.length,"位号，跟随、搜索、核线、错接演示、换座、混装、导出、切板与窄屏");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
