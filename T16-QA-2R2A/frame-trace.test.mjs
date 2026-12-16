import assert from "node:assert/strict";
import test from "node:test";
import {createFrameTrace} from "./frame-trace.mjs";
function sample(fn, opts={}) {
  let clock=0;
  const trace=createFrameTrace({browser:{},now:()=>clock,...opts});
  fn((t,...args)=>{clock=t; return trace.event(...args);});
  clock+=100;
  const r=trace.stop();
  assert.equal(r,trace.stop());
  assert.equal(trace.event("capture",50),false);
  return r;
}
test("8 seconds without a new display, incoming frames continue",()=>{
  const {summary:s}=sample(e=>{
    e(0,"capture",0); e(10,"display",0,{status:"rendered"});
    for(let n=1;n<=8;n++) e(n*1000,"capture",n);
    e(8010,"display",8,{status:"rendered"});
  });
  assert.deepEqual(s.stages.display.max_gap,{from_ms:10,to_ms:8010,ms:8000});
  assert.equal(s.stages.capture.max_gap.ms,1000);
  assert.deepEqual(s.capture_without_display,[1,2,3,4,5,6,7]);
});
test("time by matching ID even for out-of-order replies and old source",()=>{
  const {summary:s}=sample(e=>{
    e(0,"capture",1);e(5,"send",1);e(10,"capture",2);e(15,"send",2);
    e(25,"receive",2,{status:"rendered",compute_ms:8});
    e(26,"display",2,{status:"rendered",source_id:2});
    e(60,"receive",1,{status:"skipped",reason:"no_pose"});
    e(65,"display",1,{status:"held",source_id:2});
  });
  assert.equal(s.timing.send_to_receive.max_ms,55);
  assert.equal(s.timing.receive_to_display.max_ms,5);
  assert.equal(s.timing.compute.n,1);
  assert.equal(s.timing.capture_to_rendered_display.max_ms,16);
  assert.deepEqual(s.first_display_out_of_order,[1]);
  assert.deepEqual(s.different_source_ids,[[1,2]]);
});
test("separate raw fallback from rendered and count repeated presentations",()=>{
  const {summary:s}=sample(e=>{
    e(0,"capture",1);e(8,"display",1,{status:"raw",reason:"guard"});
    e(14,"display",1,{status:"raw",reason:"guard"});
    e(20,"display",3,{status:"unknown"});
  });
  assert.deepEqual(s.displayed,{raw:2,unknown:1});
  assert.equal(s.timing.capture_to_rendered_display.n,0);
  assert.equal(s.timing.capture_to_display.n,1);
  assert.deepEqual(s.duplicate_steps,[[1,"display",14]]);
  assert.deepEqual(s.display_without_capture,[3]);
});
test("missing steps are null, startup and tail are visible",()=>{
  const {summary:s}=sample(e=>{e(11,"capture",1);e(33,"mark");});
  assert.equal(s.stages.display.first_ms,null);
  assert.equal(s.stages.capture.tail_ms,122);
  assert.equal(s.stages.capture.max_gap,null);
  assert.equal(s.timing.compute.p95_ms,null);
});
test("privacy whitelist, invalid id and buffer cap",()=>{
  const r=sample(e=>{
    e(0,"capture",-1);e(1,"receive",5,{reason:"secret",img:"secret",compute_ms:-1});
    e(2,"mark");
  },{maxEvents:2});
  assert.equal(r.invalid_events,1);
  assert.equal(r.overflow_events,1);
  assert.equal(JSON.stringify(r).includes("secret"),false);
  assert.equal(r.summary.received_reasons.other,1);
});
test("heartbeat, visibility and raw video callbacks are removed at stop",()=>{
  let beat,vfc,listener;
  const browser={requestAnimationFrame:f=>(beat=f,10),cancelAnimationFrame:id=>{
    assert.equal(id,10);beat=null;
  },document:{hidden:false,addEventListener:(k,f)=>listener=f,
    removeEventListener:(k,f)=>{assert.equal(f,listener);listener=null;}}};
  const video={requestVideoFrameCallback:f=>(vfc=f,20),cancelVideoFrameCallback:id=>{
    assert.equal(id,20);vfc=null;
  }};
  const r=sample(()=>{beat();vfc(1,{mediaTime:.125,presentedFrames:7});
    browser.document.hidden=true;listener();},{browser,video});
  assert.equal(r.summary.stages.video.n,1);
  assert.equal(r.events.find(x=>x.step==="video").media_ms,125);
  assert.deepEqual([beat,vfc,listener],[null,null,null]);
});
test("JSON download using a simulated document and a real Blob",async()=>{
  const link={click(){this.clicked=true;}};
  const doc={hidden:false,addEventListener(){},removeEventListener(){},createElement:()=>link};
  const t=createFrameTrace({browser:{document:doc}});
  t.event("capture",7);
  t.event("display",7,{status:"raw",reason:"no_pose",source_id:7});
  const result=t.download();
  assert.ok(link.clicked);
  assert.equal(link.download,"t16-trace.json");
  const saved=await (await fetch(link.href)).json();
  assert.deepEqual(saved,result);
  assert.equal(saved.summary.display_reasons.no_pose,1);
});
