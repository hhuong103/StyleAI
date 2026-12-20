const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { createRequire } = require("node:module");
const { chromium } = createRequire(require.resolve("../apps/web/package.json"))("@playwright/test");

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "mediaDevices", {value:{getUserMedia:async()=>{
        const canvas=document.createElement("canvas");canvas.width=320;canvas.height=240;
        const ctx=canvas.getContext("2d");let i=0;
        setInterval(()=>{ctx.fillStyle=i++%2?"red":"blue";ctx.fillRect(0,0,320,240);},40);
        return canvas.captureStream(25);
      }}});
    });
    const payload = process.env.VTON_TRACE_FIXTURE
      ? JSON.parse(await fs.readFile(process.env.VTON_TRACE_FIXTURE,"utf8")) : null;
    const sequence=Array.isArray(payload)?payload:null;
    const fixture=sequence?sequence[0]:payload;
    const expected=new Map();
    const views=new Set();
    let count=0, foreignId=null;
    const image=await fs.readFile(require("node:path").resolve("apps/web/public/images/try-on/hanging/camel-trench.png"));
    await page.route("**/vton/frame/**",async route=>{
      const headers=route.request().headers(), id=Number(headers["x-vton-frame-id"]);
      const n=headers["x-vton-debug"]?++count:0;
      if(n) views.add(headers["x-vton-view"]);
      else assert(!headers["x-vton-view"]);
      if(n===7)foreignId=id;
      if(n===4)return route.abort("failed");
      const h={"X-Vton-Frame-Id":String(n===6?id-1:id),"X-Vton-Session":headers["x-vton-session"],
        "X-Vton-Capture":headers["x-vton-capture"],"X-Vton-Garment":route.request().url().split("/").pop(),
        "X-Vton-Rendered":String(n!==2),"X-Vton-Reason":n===2?"no_pose":"RENDERED","X-Vton-Ms":"8"};
      h["X-Vton-Run"]=n===7?"different-run":headers["x-vton-debug"]||"";
      h["X-Vton-Trace"]=JSON.stringify({geometry:{frame_id:id,target:[100,130],right:{cuts:[[9,9,9,8,8,8,7,7,7,1,7]]}}});
      if(fixture && n!==2){
        const sample=fixture.d2 ? sequence[n===9?1:n===10?2:0]
          : sequence?sequence[n===9?1:0]:fixture;
        expected.set(id,sample);
        h["X-Vton-Trace"]=JSON.stringify({pose_frame_id:id,mask_frame_id:id,
          geometry:{...sample,frame_id:id,layer_id:id}});
      }
      await route.fulfill(n===2?{status:204,headers:h}:{contentType:"image/png",headers:h,body:image});
    });
    await page.goto("http://127.0.0.1:"+(process.env.WEB_PORT||3003)+"/try-on?vtonDebug=1");
    await page.getByRole("button",{name:"Try on Summit Down Puffer"}).click();
    await page.getByRole("button",{name:"Bắt đầu đo"}).click();
    while(count<12){await page.waitForTimeout(100);if(Date.now()-started>50000)throw Error("Trace stalled");}
    await page.getByRole("button",{name:"Đánh dấu lỗi"}).click();
    const download=page.waitForEvent("download");
    await page.getByRole("button",{name:"Dừng & xuất JSON"}).click();
    const file=await download;assert.equal(file.suggestedFilename(),"t16-trace.json");
    const r=JSON.parse(await fs.readFile(await file.path(),"utf8"));
    assert(foreignId!==null&&!r.geometry.some(g=>g.id===foreignId));
    assert(r.geometry.length>=6);
    for(const g of r.geometry){
      assert.deepEqual(g.camera,[320,240]);
      if(fixture && g.metrics.axisTest){
        const sample=expected.get(g.id);
        if(sample.continuity) assert.deepEqual(g.metrics.continuity,sample.continuity);
        for(const k of ["raw","filtered","left","right","fraction","roi","size"])
          assert.deepEqual(g.metrics[k],sample[k]);
        assert(r.events.some(e=>e.step==="receive"&&e.id===g.id&&e.mask_frame_id===g.id&&e.pose_frame_id===g.id));
        continue;
      }
      assert.deepEqual(g.metrics.target,[100,130]);
      assert.deepEqual(g.metrics.right.cuts,[[9,9,9,8,8,8,7,7,7,1,7]]);
      assert(r.events.some(e=>e.step==="receive"&&e.request_id===g.id&&e.result_frame_id===g.id));
    }
    if(fixture)assert(r.geometry.some(g=>g.metrics.axisTest && r.events.some(
      e=>e.step==="display"&&e.source_id===g.id&&e.status==="rendered")));
    if(sequence){
      const shown=r.geometry.filter(g=>r.events.some(e=>e.step==="display"&&e.source_id===g.id));
      const i=shown.findIndex(g=>fixture.d2?g.metrics.d2==="B":g.metrics.left.bridge.broken);
      assert(i>0 && i+1<shown.length);
      const trio=shown.slice(i-1,i+2);
      if(fixture.d2){
        assert.deepEqual(trio.map(g=>g.metrics.d2),["A","B","C"]);
        for(const g of trio){
          assert.equal(g.metrics.layer_id,g.id);
          for(const arm of [g.metrics.left,g.metrics.right]){
            assert.equal(arm.axis.projection,1);
            assert.equal(arm.axis.lateral_px,0);
            assert.equal(arm.bridge.stages.alpha[3],1);
          }
        }
      }else{
        assert.deepEqual(trio.map(g=>g.metrics.left.bridge.broken),[false,true,false]);
        assert.deepEqual(trio.map(g=>g.metrics.continuity.pocket.first),[null,"semantic",null]);
      }
      console.log("Displayed",trio.map(g=>[g.id,g.metrics.left.bridge.stages.alpha,
        g.metrics.continuity.pocket.stages.alpha]));
    }
    assert(views.has("axes"));
    assert(r.events.some(e=>e.try_on && e.branch==="result_canvas" && e.source_id===e.id));
    assert(r.events.some(e=>e.try_on && e.branch==="live_video" && e.source_id===null));
    assert.equal(r.invalid_events,0);assert.equal(r.overflow_events,0);
    for(const [step,reason] of [["receive","no_pose"],["display","no_pose"],["drop","stale"],["error","network"],["display","ok"]])
      assert(r.events.some(e=>e.step===step&&e.reason===reason),step+" "+reason);
    assert(r.events.some(e=>e.step==="mark"));assert(r.video_callback_attached);
    console.log("PASS",r.summary.displayed,r.summary.received_reasons);
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
const started=Date.now();
