"use strict";
// 在独立测试浏览器操作，选择由本仓库生成的公开案例。没有外部服务。
const {chromium}=require("playwright-core");
const path=require("node:path"),fs=require("node:fs"),assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const file=process.argv[2];
const offline=!file.startsWith("http:");
const target=offline?pathToFileURL(path.resolve(file)).href:file;
if(!offline&&!target.startsWith("http://127.0.0.1:")) throw Error("仅接受本地工作台地址");
const out=path.resolve(".cache","qa",offline?"file_review":"server_review");
fs.mkdirSync(out,{recursive:true});
const check=async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_EXE||"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    args:["--no-first-run","--disable-default-apps","--disable-extensions","--disable-gpu","--disable-background-networking","--renderer-process-limit=1"]});
  const errors=[],requests=[];
  try {
    const tab=await browser.newPage({viewport:{width:1440,height:880},acceptDownloads:true});
    tab.setDefaultTimeout(8000);
    await tab.route("**/*",r=>{
      const u=r.request().url();
      if(u.startsWith("file:")||u.startsWith("blob:")||u.startsWith("http://127.0.0.1:")) {
        requests.push(u);r.continue();
      } else {errors.push("外部访问 "+u);r.abort();}
    });
    tab.on("pageerror",e=>{errors.push(e.message);console.log(e.stack?.slice(0,450));});
    const q=s=>tab.locator(s),click=s=>q(s).first().click(),content=s=>q(s).first().textContent();
    const snap=async name=>{await tab.waitForTimeout(130);await tab.screenshot({path:path.join(out,name+".png")});};
    const download=async (sel,n)=>{
      const next=tab.waitForEvent("download");
      await click(sel);const d=await next;
      await d.saveAs(path.join(out,n));
    };
    const upload=async (sel,name,buffer)=>{
      const event=tab.waitForEvent("filechooser");
      await click(sel);
      await (await event).setFiles(buffer?{name,mimeType:"application/octet-stream",buffer:Buffer.from(buffer)}:name);
      await tab.waitForTimeout(110);
    };
    const viewport=async(w,h)=>{
      await tab.setViewportSize({width:w,height:h});await tab.waitForTimeout(50);
      const dims=await tab.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
      assert(dims[0]<=dims[1]+1,JSON.stringify(dims));
    };
    await tab.goto(target);await tab.evaluate(()=>document.fonts.ready);
    await click("#viewToggle");await click("#kelvin");
    await q("#kLab").waitFor();
    assert.match(await content("#kMetrics"),/16.69/);
    await click("[data-k-rev=D3]");assert.match(await content("#kMetrics"),/25.60/);
    await click("[data-k-rev=D3K2]");await click("[data-cut='1']");
    await tab.waitForFunction(()=>document.querySelector("#kPhoto").complete);
    assert.equal(await q("#kPhoto").evaluate(x=>x.naturalWidth),832);
    await snap("kelvin");
    await click("#kFault");assert.match(await content("#kStatus"),/仍经红线/);
    assert.equal(await q("#kBypass").count(),1);
    await q("#kSlider").fill("3");assert.match(await content("#kHeat"),/72 mW/);
    await snap("bypass");
    await click("#kFault");assert.match(await content("#kStatus"),/与 Q2.2 分离/);
    assert.equal(await q("#kBypass").count(),0);
    assert.match(await content("#kVolts"),/24 mV/);
    await click("#kFault");await click("[data-k-rev=D3]");
    assert.equal(await q("#kFault,#kBypass").count(),0);
    await click("[data-k-rev=D3K2]");assert.equal(await q("#kBypass").count(),0);
    await click("[data-cut='2']");assert.match(await content("#kStatus"),/U2\.8/);
    await click("#close");
    await click("#viewToggle");await click("[data-mark=J3]");await click("#rvFromPart");
    assert.match(await content(".rvResult"),/逐针定义一致/);
    await upload("#rvWireIn","examples/can_flipped.csv");
    assert.equal(await q(".rvIssue").count(),2);await snap("harness");
    await download("#rvSave","flipped.zip");await download("#rvWireOut","flipped.csv");
    await q('[data-link="2"]').selectOption("3");assert.match(await content(".rvRail"),/重复接入/);
    await q('[data-link="3"]').selectOption("4");assert.equal(await q(".rvIssue").count(),0);
    await q("#rvDirection").selectOption("front");
    await download("#rvWireJson","fixed.json");
    await click("#rvMistake");assert.equal(await q(".rvIssue").count(),2);
    await click("#rvRestore");assert.equal(await q(".rvIssue").count(),0);
    await upload("#rvWireIn","broken.csv","ref,device_pin\nbad,1");
    await q("#modal[open]").waitFor();await click("#close");
    assert.equal(await q(".rvIssue").count(),0);await snap("corrected");
    await click("[data-review=parts]");
    await q("#rvFind").fill("C28233");assert.equal(await q(".rvLocate").count(),3);
    await click("[data-locate=C8]");assert.match(await content(".rvPartDetail h2"),/C8/);
    await click("#rvMark");await click("[data-twin=C1]");
    await click("#rvZoom");await click("[data-show-net=VBUS]");await snap("same");
    await click("#rvZoom");await click("#rvBadBom");
    assert.match(await content(".rvConflict"),/100nF → 10uF/);
    assert.match(await content(".rvConflict"),/100V → 25V/);
    assert.match(await content(".rvConflict"),/C0805 → C1206/);
    await snap("bom");await download("#rvSave","bom.zip");
    await click("#rvOnly");assert.equal(await q(".rvLocate").count(),1);
    await click("#rvClearBom");assert.equal(await q(".rvConflict").count(),0);
    await click("[data-review=traces]");await click("#rvTraceZoom");
    assert.match(await content(".rvTraceResult"),/16.69/);
    await snap("traces");await click("#rvKelvin");await click("#close");
    await click("[data-review=diff]");await click("#rvSwap");await q("#rvFocus").waitFor();
    assert.match(await content(".rvPitch"),/5.08 → 2.50/);
    await snap("socket");await download("#rvSave","socket.zip");
    await click("[data-compare=old]");await click("[data-compare=new]");await click("[data-compare=both]");
    await click("#rvFocus");await click("#rvFreeze");await click("#rvSwitch");await q(".rvLogic").waitFor();
    assert.equal(await q(".rvLogicRow").count(),4);
    assert.equal(await q("[data-difference]").count(),6);
    await snap("quad");await download("#rvSave","quad_report.zip");
    await click("#rvSwitch");await q(".mapBoard").waitFor();
    const input=process.env.ROBO_TEST_PCB;
    if(input) {
      const src=fs.readFileSync(input,"utf8"),n=requests.length;
      await upload("#rvLoad",input);await q("#rvExit").waitFor();
      assert.match(await content("#rvCount"),/47 个位号 · 118 个脚/);
      const id=src.split(/\r?\n/).find(l=>l.startsWith('{"type":"ATTR"')&&l.includes('"value":"J3"'));
      const ref=JSON.parse(id.split("||")[1].slice(0,-1)).parentId;
      const line=src.split(/\r?\n/).find(l=>l.startsWith('{"type":"PAD_NET"')&&l.includes(ref)&&l.includes('"padNet":"CAN_H"'));
      const changed=src.replace(line,line.replace('"padNet":"CAN_H"','"padNet":"CAN_L"'));
      assert.notEqual(changed,src);
      await upload("#rvLoad","revision.epcb2",changed);
      assert.equal(await q("[data-difference]").count(),1);
      await snap("imported");await download("#rvSave","imported.zip");
      await upload("#rvLoad","oops.epcb2","partial");
      await q("#modal[open]").waitFor();await click("#close");
      assert.equal(await q("[data-difference]").count(),1);
      await click("[data-review=cable]");await q("#rvConnector").selectOption("J3");
      assert.match(await content(".rvResult"),/待处理/);
      assert.equal(await q("#rvMistake").count(),0);
      await upload("#rvWireIn","device.json",JSON.stringify(["PWR_1","GND","CAN_L","CAN_H"].map((s,i)=>({ref:"J3",device_pin:String(i+1),board_pin:String(i+1),device_signal:s}))));
      assert.equal(await q(".rvIssue").count(),1);
      assert.match(await content(".rvIssue"),/J3\.4.*CAN H\/L/);
      await upload("#rvLoad",input);
      assert.equal(await q("[data-difference]").count(),0);
      await click("[data-review=traces]");
      assert.equal(await q("#rvShunt").inputValue(),"");
      await q("#rvShunt").selectOption("R8");
      assert.match(await content(".rvTraceResult"),/U2.9/);await snap("external_traces");
      await click("[data-review=parts]");await upload("#rvBomIn","examples/bom_conflict.csv");
      assert.match(await content(".rvConflict"),/型号/);
      assert.equal(requests.length,n);
      assert.equal(fs.readFileSync(input,"utf8"),src);
      await click("#rvExit");assert.equal(await q(".rvConflict").count(),0);
    }
    for(const [w,h] of [[1366,768],[1100,720],[920,720],[768,980],[390,844],[360,760]]) {
      for(const k of ["cable","parts","traces","diff"]) {
        await click("[data-review="+k+"]");await viewport(w,h);
        if([1366,360].includes(w)) await snap(k+w);
      }
    }
    assert.deepEqual(errors,[]);
    console.log("REVIEW PASS",offline?"single":"local",input?"with PCB":"without PCB");
  } finally {await browser.close();}
};
check().catch(e=>{console.error(e);process.exitCode=1;});
