// T16-QA-2R.2A. No network, camera, pixel access, storage or automatic start.
// Use a separate instance per run. Only the existing app can supply frame IDs.
const steps = ["capture", "send", "receive", "display", "drop", "error", "mark"];
const states = ["rendered", "raw", "held", "skipped", "error", "unknown"];
const reasons = ["ok","low_landmark_visibility","no_pose","out_of_frame",
  "guard","empty_alpha","busy","stale","timeout","cancelled","decode","network",
  "renderer","invalid_torso","unsupported_orientation","outside_frame","low_coverage","camera","encode","reset","manual","other","unknown"];
const idOK = n => Number.isSafeInteger(n) && n >= 0;
const validMs = n => Number.isFinite(n) && n >= 0;
const round = n => Math.round(n * 100) / 100;
const frequency = (rows, key) => {
  const counts = {};
  for (const row of rows) {
    const label = row[key] ?? "unknown";
    counts[label] = (counts[label] ?? 0) + 1;
  }
  return counts;
};
function stats(values) {
  const v = [...values].sort((a,b) => a-b);
  const pct = p => v.length ? round(v[Math.ceil(p * v.length)-1]) : null;
  return {n:v.length, median_ms:pct(0.5), p95_ms:pct(0.95), max_ms:pct(1)};
}
function gaps(rows, end) {
  if (!rows.length) return {n:0,first_ms:null,max_gap:null,tail_ms:null};
  let max = null;
  for (let i=1; i<rows.length; i++) {
    const from = rows[i-1].t, to = rows[i].t;
    if (!max || to-from > max.ms) max = {from_ms:from,to_ms:to,ms:to-from};
  }
  if (max) max.ms = round(max.ms);
  return {n:rows.length,first_ms:rows[0].t,max_gap:max,tail_ms:round(end-rows.at(-1).t)};
}

// Timestamps use only the browser's monotonic clock. No server/browser subtraction.
export function summarize(rows, endMs) {
  const byStep = key => rows.filter(x => x.step === key);
  const view = byStep("display");
  const rendered = view.filter(x => x.status === "rendered");
  const ids = new Map(), duplicate = [], unmatched = [], backwards = [];
  const durations = {capture_to_display:[], send_to_receive:[], receive_to_display:[],
    capture_to_rendered_display:[],server:[],compute:[]};
  let high = -1;
  for (const r of rows) {
    if (!idOK(r.id)) continue;
    if (!ids.has(r.id)) ids.set(r.id, {});
    const frame = ids.get(r.id);
    if (frame[r.step] !== undefined) {
      duplicate.push([r.id,r.step,r.t]);
      continue; // First event per step and id for durations.
    }
    frame[r.step] = r.t;
    if (r.step === "receive") {
      if (frame.send !== undefined) durations.send_to_receive.push(r.t-frame.send);
      for (const k of ["server","compute"]) if(validMs(r[k+"_ms"])) durations[k].push(r[k+"_ms"]);
    }
    if (r.step === "display") {
      if (r.id < high) backwards.push(r.id);
      high = Math.max(high,r.id);
      if (frame.capture === undefined) unmatched.push(r.id);
      else {
        durations.capture_to_display.push(r.t-frame.capture);
        if (r.status === "rendered" && (r.source_id == null || r.source_id === r.id))
          durations.capture_to_rendered_display.push(r.t-frame.capture);
      }
      if (frame.receive !== undefined) durations.receive_to_display.push(r.t-frame.receive);
    }
  }
  return {
    stages:Object.fromEntries(["heartbeat","video","capture","send","receive","display",
      "rendered_display","drop","error"].map(s=>[s,gaps(s==="rendered_display"?rendered:byStep(s),endMs)])),
    displayed:frequency(view,"status"), display_reasons:frequency(view,"reason"),
    received:frequency(byStep("receive"),"status"),
    received_reasons:frequency(byStep("receive"),"reason"),
    different_source_ids:view.filter(r=>idOK(r.source_id)&&r.id!==r.source_id).map(r=>[r.id,r.source_id]),
    duplicate_steps:duplicate, display_without_capture:unmatched,
    first_display_out_of_order:backwards,
    capture_without_display:[...ids].filter(([,f])=>f.capture!==undefined&&f.display===undefined).map(([id])=>id),
    timing:Object.fromEntries(Object.entries(durations).map(([k,v])=>[k,stats(v)]))
  };
}

export function createFrameTrace({video=null, runId=null, maxEvents=20000, now=()=>performance.now(),
                                  browser=globalThis}={}) {
  const geometry = [];
  const rows = [], start = now(), doc = browser.document;
  const supported = typeof video?.requestVideoFrameCallback === "function"
    && typeof video?.cancelVideoFrameCallback === "function";
  let stopped = false, skipped = 0, raf, vfc, report;
  const elapsed = () => round(now()-start);
  const push = (step, data={}) => {
    if (stopped) return;
    if (rows.length>=maxEvents) { skipped++; return; }
    rows.push({t:elapsed(),step,...data});
  };
  const visibility = () => push("visibility",{hidden:!!doc?.hidden});
  const beat = () => {
    if(stopped) return;
    push("heartbeat");
    raf=browser.requestAnimationFrame(beat);
  };
  const onVideo = (_,meta) => {
    if(stopped) return;
    push("video",{presented:idOK(meta.presentedFrames)?meta.presentedFrames:null,
                  media_ms:validMs(meta.mediaTime)?round(meta.mediaTime*1000):null});
    vfc=video.requestVideoFrameCallback(onVideo);
  };
  if(doc) { visibility(); doc.addEventListener("visibilitychange",visibility); }
  if(typeof browser.requestAnimationFrame==="function") raf=browser.requestAnimationFrame(beat);
  if(supported) vfc=video.requestVideoFrameCallback(onVideo);
  function event(step,id,details={}) {
    // Malformed events indicate an instrumentation problem. Never stop the renderer.
    if (!steps.includes(step) || (!idOK(id) && step!=="mark")) {
      push("invalid_event"); return false;
    }
    const d=details??{};
    const data={id:idOK(id)?id:null};
    if(typeof d.try_on==="boolean") data.try_on=d.try_on;
    if(d.branch==="manual_stop" || d.branch==="live_video") data.branch=d.branch;
    if(step==="display" && d.status==="rendered") data.branch="result_canvas";
    if(step==="receive" || step==="display" || step==="drop" || step==="error") {
      data.status=states.includes(d.status)?d.status:"unknown";
      data.reason=reasons.includes(d.reason)?d.reason:(d.reason?"other":"unknown");
      data.source_id=idOK(d.source_id)?d.source_id:null;
    }
    if(step==="receive") {
      for(const k of ["request_id","pose_frame_id","mask_frame_id","result_frame_id"]) data[k]=idOK(d[k])?d[k]:null;
      for(const k of ["server_ms","compute_ms"]) data[k]=validMs(d[k])?round(d[k]):null;
    }
    if(step==="receive" && !stopped && rows.length<maxEvents && d.geometry &&
       data.request_id===id && data.result_frame_id===id && d.geometry.frame_id===id) {
      geometry.push({id, camera:d.camera, input:d.input, mirror_display:true,
                     padding:0, mirror_input:false, metrics:d.geometry});
    }
    push(step,data);
    return !stopped;
  }
  function stop() {
    if (stopped) return report;
    stopped=true;
    const end=elapsed();
    if(raf!=null) browser.cancelAnimationFrame(raf);
    if(vfc!=null) video.cancelVideoFrameCallback(vfc);
    doc?.removeEventListener("visibilitychange",visibility);
    report={run_id:runId,version:"T16-QA-2R.2A",duration_ms:end,video_callback_attached:supported,
      overflow_events:skipped,invalid_events:rows.filter(r=>r.step==="invalid_event").length,
      summary:summarize(rows,end),geometry,events:rows};
    return report;
  }
  function download() {
    const result=stop();
    const url=URL.createObjectURL(new Blob([JSON.stringify(result)],{type:"application/json"}));
    const link=doc.createElement("a");
    link.href=url; link.download="t16-trace.json"; link.click();
    setTimeout(()=>URL.revokeObjectURL(url),3000);
    return result;
  }
  return {event,stop,download};
}
