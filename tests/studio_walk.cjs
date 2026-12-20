const { chromium }=require("playwright-core");
const fs=require("node:fs"), path=require("node:path"),assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const out=path.resolve(".cache","qa");
fs.mkdirSync(out,{recursive:true});
let failures=[];

(async()=>{
  if(!process.argv[2]) throw Error("请传入单文件工作台的 HTML 文件名或本机工作台地址");
  const target=process.argv[2].startsWith("http")?process.argv[2]:pathToFileURL(path.resolve(process.argv[2])).href;
  if(!target.startsWith("file:")&&!target.startsWith("http://127.0.0.1:")) throw Error("仅测试本地工作台");
  const edge=await chromium.launch({executablePath:process.env.EDGE_EXE||"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    headless:true,args:["--no-first-run","--no-default-browser-check","--disable-default-apps","--disable-extensions","--disable-gpu","--disable-background-networking","--renderer-process-limit=2"]});
  try {
    const ctx=await edge.newContext({viewport:{width:1440,height:920},acceptDownloads:true});
    const tab=await ctx.newPage();
    tab.setDefaultTimeout(7900);
    await tab.route("**/*",r=>{
      const url=r.request().url();
      if(url.startsWith("file:")||url.startsWith("blob:")||url.startsWith("http://127.0.0.1:")) r.continue();
      else {failures.push(url);r.abort();}
    });
    tab.on("pageerror",e=>{console.log("pageerror",e.message,e.stack?.slice(0,470));failures.push(e.message);});
    tab.on("console",m=>{if(m.type()==="error")console.log("console",m.text().slice(0,220));});
    const $=sel=>tab.locator(sel);
    const act=sel=>$(sel).first().click();
    const report=async label=>{await tab.waitForTimeout(170);await tab.screenshot({path:path.join(out,label+".png")});};
    const unpack=async (button,name)=>{
      const download=tab.waitForEvent("download",{timeout:9000});
      await act(button);
      const item=await download;
      await item.saveAs(path.join(out,name));
    };
    await tab.goto(target,{timeout:20000});
    await tab.evaluate(()=>document.fonts.ready);
    await report("desk");
    if(process.argv.includes("--smoke")) {assert.deepEqual(failures,[]);return;}
    assert.match(await $(".purpose").innerText(),/机器人需求.*可装配的分电板/);
    assert.match(await $(".purpose").innerText(),/配置.*核对.*导出/);
    assert.match(await $("[data-page=review]").innerText(),/已有板复核/);
    assert.equal(await $("#diagram .pcb .part").count(),47);
    assert.equal(await $("#diagram .drop").count(),86);
    assert.equal(await $("#diagram .plane").count(),2);
    await act("#help");
    assert.match(await $("#dialogBody").innerText(),/RoboPower 的主线/);
    assert.match(await $("#dialogBody").innerText(),/配置机器人需求/);
    assert.match(await $("#dialogBody").innerText(),/孔位、线束端和物料定义都匹配/);
    let dialogBounds=await $("#modal").evaluate(e=>{const r=e.getBoundingClientRect();return [r.top,r.bottom];});
    assert(dialogBounds[0]>=0&&dialogBounds[1]<=920);
    await report("mainline_help");
    await act("#close");
    await act("#how");await report("guide");
    for(let step=0;step<6;step++) await act("#tourNext");
    assert(!(await $("#steps").isVisible()));
    await act("[data-layer=ports]");await report("connect");
    assert.equal(await $("#portGuide button").count(),8);
    await act("[data-mark=J4]");assert.match(await $("#partBox").textContent(),/PWR_2/);
    await act("#closePart");
    await act("[data-layer=top]"); await report("top");
    await act("#inspect"); await report("lens");
    assert(await $("#lens").isVisible());
    await act("#next");await act("#prev");
    await act("#closeLens"); await act("[data-layer=bottom]");
    await report("bottom");
    const displayed=async sel=>$(sel).evaluateAll(nodes=>nodes.filter(n=>getComputedStyle(n).display!=="none").length);
    assert.equal(await displayed("#diagram .l1"),0);
    assert((await displayed("#diagram .l2"))>0);
    await act("#planes"); assert.equal(await displayed("#diagram .plane"),0);await act("#planes");
    await act("#tears");assert.equal(await displayed("#diagram .drop"),0);await act("#tears");
    await act("[data-layer=assembly]");
    await act("#diagram .part[data-ref=J8] .body");
    assert.match(await $("#partBox").textContent(),/CTRL5/);
    await report("part");
    await act("#swapPart");
    await tab.waitForFunction(()=>document.querySelector("#diagram .part[data-ref=J8] .body")&&document.getElementById("portJ8").value==="1");
    await act("#portToggle");await act("#allXh");
    await tab.waitForFunction(()=>document.querySelector("#diagram .part[data-ref=J10]")&&!document.querySelector("#generate").disabled);
    await report("ports");
    await act("[data-page=wiring]");await report("wire");
    await act("[data-filter=all]");
    await $('[data-assign="C1"]').first().selectOption("hand");
    await act("[data-filter=hand]");
    assert.match(await $("#tables").textContent(),/C1/);
    await report("parts");
    await act("[data-page=checks]");await report("checks");
    await act("[data-page=design]");
    await $("#dc").fill("2.5");assert(await $("#generate").isDisabled());
    await $("#dc").fill("1.25"); await $("#aux").fill("0.55");await $("#vin").fill("24");
    assert(!(await $("#generate").isDisabled()));
    await unpack("#save","edited.json");
    const offline=target.startsWith("file:");
    if(offline) await unpack("#generate","edited.zip");
    else {await act("#generate");await $("#download").waitFor();await unpack("#download","server.zip");}
    await act("#close");
    await act("#reset");await $("#file").setInputFiles(path.join(out,"edited.json"));
    await tab.waitForFunction(()=>document.querySelector("#vin").value==="24"&&!document.querySelector("#generate").disabled);
    assert.equal(await $("#portJ7").inputValue(),"1");
    await act("[data-mode='4']");
    await tab.waitForFunction(()=>document.querySelector(".flowCell")!==null);
    assert.equal(await $("#diagram .pcb").count(),0);
    assert.equal(await $(".flowCell").count(),4);
    assert(await $("#generate").isDisabled());
    await $("#dc").fill("1");await report("quad");
    if(offline) {await unpack("#generate","quad.zip");await act("#close");}
    await act("[data-mode=plan]");
    await $("#branches").fill("8");assert.equal(await $("#names input").count(),8);
    await $("#branch_dc_a").fill("1.25");
    await report("plan");
    assert.match(await $("#state").textContent(),/超出/);
    await $("#names input").first().fill("=1");assert(await $("#generate").isDisabled());
    await $("#names input").first().fill("左轮");
    if(offline) await unpack("#generate","plan.zip");
    await act("#split");
    await $('#names [data-amps="0"]').fill("0.2");
    await $('#names [data-signal="0"]').selectOption("UART");
    await $('#names [data-signal="1"]').selectOption("POWER");
    assert.match(await $("#diagram").textContent(),/UART/);
    await unpack("#save","mixed.json");
    if(offline) await unpack("#generate","mixed.zip");
    else {await act("#generate");await $("#download").waitFor();await unpack("#download","mixed_server.zip");await act("#close");}
    await act("[data-page=wiring]");assert.match(await $("#tables").textContent(),/UART/);
    await act("[data-page=design]");
    await act("[data-mode='2']");await act("#reset");
    await tab.waitForFunction(()=>document.querySelectorAll(".pcb .part").length===47);
    if(offline){await unpack("#generate","default.zip");await act("#close");}

    await act("#nets [data-net=can]");await report("can");await act("#nets [data-net=all]");
    await act("[data-page=checks]");
    assert.match(await $("#checkBody").textContent(),/92\.27/);
    assert.match(await $("#checkBody").textContent(),/92\.93/);
    assert.match(await $("#checkBody").textContent(),/108\.43°/);
    await $(".compare").scrollIntoViewIfNeeded();await report("compare");
    await act("[data-page=design]");
    await act("#more");assert.notEqual(await $("#fit").textContent(),"100%");
    await act("#fit");
    for (const [w,h] of [[1366,768],[1100,720],[920,710],[390,844],[360,720]]) {
      await tab.setViewportSize({width:w,height:h});
      await report("w"+w);
      const dims=await tab.evaluate(()=>[document.documentElement.scrollWidth,document.body.clientWidth,document.querySelector(".settings").scrollHeight-document.querySelector(".settings").clientHeight]);
      console.log("dims",w,dims);assert(dims[0]<=dims[1]+1);
    }
    await act("[data-layer=ports]");await report("mobile_guide");
    await act("[data-page=wiring]");await report("mobile_wiring");
    await act("[data-page=checks]");await report("mobile_checks");
    await act("#help");
    dialogBounds=await $("#modal").evaluate(e=>{const r=e.getBoundingClientRect();return [r.top,r.bottom];});
    assert(dialogBounds[0]>=0&&dialogBounds[1]<=720);
    await report("mobile_mainline_help");
    await act("#close");
    assert.deepEqual(failures,[]);
    console.log("UI PASS",offline?"file":"server");
  } finally {await edge.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
