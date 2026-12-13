"""T14-2A: export a minimal frozen T13-2 CPU bundle; local camera benchmark.
No training, no GPU, no camera frames persisted. Export in Colab, then run on PC.
The renderer source is hash checked and instrumented in memory with T13-2's
existing instrument_timed(). Its original main() loads assets/models; only the
run_clip dispatch is replaced at runtime. No video encoders or per-frame IPC.
"""
from pathlib import Path
from datetime import datetime
import argparse
import hashlib
import importlib.metadata as metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from collections import Counter

os.environ['CUDA_VISIBLE_DEVICES'] = ''
import cv2
import numpy as np

ROOT = Path('/content/drive/MyDrive/Texture_VTON_Lab/output/T12D1_heldout_video/1796875462743996530')
REF = ROOT / 'T13_2_integrated_exact_optimization/20261212_100251_642548'
T14 = ROOT / 'T14_1_transport_benchmark/20261212_145453_414937'
ENGINE = 'T13_2_integrated_exact_optimization.py'
ENGINE_SHA = 'cd37f82fe0c025ed434dc7e18bdba90306e645bc70621819ba9999de1c3eb7a2'
SOURCE = 'T09A_RGB_Capture_Pilot.py'
SOURCE_SHA = 'db510aa477b706407edace3cf16afe406ae8dfed43922ef21648871989bea393'
POSE_SHA = '59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a'
SEG_SHA = 'c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0'
SCRIPT = 'T14_2_portable_cpu.py'
ASSETS = ('output/garment_texture.png', 'output/frame34_refined_mesh.npz', 'output/frame34_pose_landmarks.npz')
BASE = None
PENDING = None
PACKET = None


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')


def check_env():
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    import pandas
    import PIL
    assert mp.__version__ == '1.3.0', f'Expected MediaPipe 1.3.0, found {mp.__version__}'
    return dict(python=sys.version.split()[0], platform=sys.platform, mediapipe=mp.__version__,
                opencv=cv2.__version__, numpy=np.__version__, pandas=pandas.__version__, pillow=PIL.__version__)


def requirement_lines():
    # Use the observed versions; choose one desktop-capable OpenCV distribution.
    lines = [f'{p}=={metadata.version(p)}' for p in ('mediapipe', 'numpy', 'pandas', 'Pillow')]
    candidates = []
    for p in ('opencv-contrib-python', 'opencv-python', 'opencv-contrib-python-headless', 'opencv-python-headless'):
        try:
            ver = metadata.version(p)
        except metadata.PackageNotFoundError:
            continue
        if ver.startswith(cv2.__version__ + '.') or ver == cv2.__version__:
            candidates.append((p, ver))
    assert candidates, 'Cannot identify OpenCV package matching imported cv2'
    p, ver = candidates[0]
    lines.append(f'{p.removesuffix("-headless")}=={ver}')
    return lines


def verified_bundle(folder):
    folder = Path(folder)
    manifest = json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    entries = manifest['files']
    mandatory = {SCRIPT, ENGINE, 'replay/'+SOURCE, 'requirements.txt', 'replay/models/pose_landmarker_lite.task'} | {'replay/'+p for p in ASSETS}
    assert mandatory <= set(entries), 'Incomplete bundle manifest'
    for rel, digest in entries.items():
        p = folder/rel
        assert p.resolve().is_relative_to(folder.resolve()) and p.is_file(), f'Missing/invalid bundle path: {rel}'
        assert sha(p) == digest, f'Bundle hash mismatch: {rel}'
    assert entries[ENGINE] == ENGINE_SHA and entries['replay/'+SOURCE] == SOURCE_SHA
    assert entries['replay/models/pose_landmarker_lite.task'] == POSE_SHA
    segs = [p for p, h in entries.items() if p.startswith('replay/models/') and h == SEG_SHA]
    assert len(segs) == 1, 'Missing or ambiguous segmentation model'
    return manifest


# This function is unchanged from T14-1: exactly the same T13-2 postprocessing.
def on_render(local,prov,split,composite):
    global PENDING
    assert PENDING is None,'Unfinished renderer output'
    f=BASE.frame_id(local);d=dict(prov)
    for saved,name in [('rgb','rgb'),('warped','warped'),('protection','p'),('visible_alpha','a'),('core','core'),('hand','hand'),('valid','valid'),('baseline_rgb','out')]:d[saved]=local[name]
    d['semantic_labels']=d['conf'].argmax(axis=-1).astype(np.int64)
    row,layers=BASE.process_frame(d,split,composite)
    assert row['guard_pass'] is True,'Unified guard failed'
    rgb=np.asarray(layers['result_rgb']);assert rgb.dtype==np.uint8 and rgb.shape==d['rgb'].shape
    PENDING=dict(frame=f,guard_pass=True,result=rgb.copy(),compute_ms=(time.perf_counter()-local['_unified_started'])*1000)


def on_finish(local):
    global PENDING, PACKET
    try:
        if sys.exc_info()[0] is not None:
            return
        f = BASE.frame_id(local)
        rec = local.get('rec', {})
        rendered = bool(rec.get('rendered', False))
        assert PACKET is None, 'Duplicate result'
        if rendered:
            assert PENDING is not None and PENDING['frame'] == f
            PACKET = dict(**PENDING, rendered=True, reason='RENDERED')
        else:
            assert PENDING is None, 'Rendered output with skipped status'
            PACKET = dict(frame=f, rendered=False, guard_pass=False,
                          reason=str(rec.get('reason') or 'RENDERER_SKIPPED'),
                          compute_ms=(time.perf_counter()-local['_unified_started'])*1000)
    finally:
        PENDING = None


def direct_frame(renderer, detector, segmenter, mp, assets, save, bgr, fid, ts, max_side):
    global PACKET, PENDING
    assert PACKET is None and PENDING is None
    rgb = renderer.resize_frame(bgr, max_side)
    # Use the same process() entrypoint and original gate as the video renderer.
    # Its returned baseline RGB is intentionally not the integrated result.
    _, rec = renderer.process(rgb, detector, segmenter, mp, ts, *assets,
                              fid=fid, save=save, safe_preview=False)
    packet, PACKET = PACKET, None
    assert packet is not None and packet['frame'] == fid
    assert packet['rendered'] == bool(rec.get('rendered', False))
    if packet['rendered']:
        assert packet['guard_pass'] and packet['result'].shape == rgb.shape
    shown = cv2.cvtColor(packet['result'] if packet['rendered'] else rgb, cv2.COLOR_RGB2BGR)
    row = {k: v for k, v in packet.items() if k != 'result'}
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), shown, row


class _Finished(BaseException):
    def __init__(self, value):
        self.value = value


def dispatch_main(renderer, work, video, max_side, callback):
    """Preserve original asset/model setup; replace the video-loop dispatch only.
    The custom exception unwinds the original ImageSegmenter context manager.
    """
    calls = 0
    old = renderer.run_clip
    def run_clip(video, first, last, stride, max_side, mp, pose_options, segmenter, assets, save, safe_preview=False):
        nonlocal calls
        calls += 1
        assert calls == 1 and first == 0 and stride == 1 and not safe_preview
        assert isinstance(assets, tuple) and len(assets) == 5
        with mp.tasks.vision.PoseLandmarker.create_from_options(pose_options) as detector:
            result = callback(renderer, detector, segmenter, mp, assets, save, max_side)
        raise _Finished(result)
    renderer.run_clip = run_clip
    try:
        try:
            renderer.main(work, video, [(0, 1)], 1, max_side, False)
        except _Finished as done:
            assert calls == 1
            return done.value
        raise RuntimeError('Reference main did not dispatch to the portable frame loop')
    finally:
        renderer.run_clip = old


def run_bundle(folder, video, max_side, callback):
    global BASE, PENDING, PACKET
    manifest = verified_bundle(folder)
    environment = check_env()
    BASE = load_module(folder/ENGINE, 'portable_frozen_t13_2')
    BASE.FRAMES = range(1_000_000)
    PENDING = PACKET = None
    old_hook = sys.modules.get('regression_hook')
    hook = types.ModuleType('regression_hook')
    hook.on_render, hook.on_finish, hook.time = on_render, on_finish, time
    sys.modules['regression_hook'] = hook
    try:
        with tempfile.TemporaryDirectory(prefix='vton_cpu_') as td:
            work = Path(td)/'replay'
            shutil.copytree(folder/'replay', work)
            report = Path(td)/'report'; report.mkdir()
            # Mirror the proven T14-1 substitution for legacy diagnostic paths.
            raw = (work/SOURCE).read_text(encoding='utf-8')
            text, owner = BASE.instrument_timed(raw.replace(str(BASE.PROV), str(report)))
            assert owner == 'process'
            (work/SOURCE).write_text(text, encoding='utf-8')
            renderer = load_module(work/SOURCE, 'portable_instrumented_renderer')
            if video is None:
                # main() verifies input existence. Only our callback opens a camera.
                # The placeholder is not a video and is never decoded by run_clip.
                video = Path(td)/'camera_placeholder.mp4'; video.touch()
            result = dispatch_main(renderer, work, Path(video), max_side, callback)
            result.update(environment=environment, engine='T13-2', renderer_sha256=SOURCE_SHA,
                          max_side=max_side, resolution_approved=False, real_time_proven=False,
                          production_policy_changed=False, automatic_quality_pass=False,
                          gpu_requested=False, camera_images_saved=False,
                          model_init_once=True, frame_ipc=False, browser_rpc=False,
                          bundle_files_unchanged=all(sha(folder/p)==v for p,v in manifest['files'].items()))
            assert result['bundle_files_unchanged']
            return result
    finally:
        PENDING = PACKET = BASE = None
        if old_hook is None:
            sys.modules.pop('regression_hook', None)
        else:
            sys.modules['regression_hook'] = old_hook


def stats(values):
    if not values:
        return None
    a = np.asarray(values, dtype=float)
    assert np.isfinite(a).all()
    return dict(mean=float(a.mean()), p50=float(np.median(a)), p95=float(np.percentile(a, 95)))


def summarize(rows, elapsed, warmup=5):
    measured = rows[warmup:]
    rendered = [r for r in measured if r['rendered']]
    return dict(attempted=len(rows), rendered=sum(r['rendered'] for r in rows),
                coverage_percent=100*sum(r['rendered'] for r in rows)/len(rows) if rows else 0.,
                measured_frames=len(measured), measured_rendered_frames=len(rendered),
                measured_coverage_percent=100*len(rendered)/len(measured) if measured else 0.,
                measured_window_seconds=elapsed,
                response_fps=len(measured)/elapsed if elapsed>0 else None,
                rendered_fps=len(rendered)/elapsed if elapsed>0 else None,
                rendered_compute_ms=stats([r['compute_ms'] for r in rendered]),
                rendered_capture_to_display_submit_ms=stats([r['capture_to_display_submit_ms'] for r in rendered if 'capture_to_display_submit_ms' in r]),
                all_frame_capture_to_display_submit_ms=stats([r['capture_to_display_submit_ms'] for r in measured if 'capture_to_display_submit_ms' in r]),
                capture_age_at_processing_ms=stats([r['capture_age_at_processing_ms'] for r in measured if 'capture_age_at_processing_ms' in r]),
                all_rendered_guards_pass=bool(any(r['rendered'] for r in rows)) and all(r['guard_pass'] for r in rows if r['rendered']),
                skip_reasons=dict(Counter(r['reason'] for r in rows if not r['rendered'])))


def smoke_callback(video, start=22, frames=6):
    def callback(renderer, detector, segmenter, mp, assets, save, max_side):
        cap = cv2.VideoCapture(str(video))
        assert cap.isOpened(), 'Smoke control video cannot be opened'
        rows = []; last_ts = -1
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS)); assert np.isfinite(fps) and fps>0
            for i in range(start):
                ok, _ = cap.read(); assert ok, 'Smoke control prefix missing'
            for i in range(frames):
                ok, bgr = cap.read(); assert ok and bgr is not None
                ts = max(last_ts+1, round(i*1000/fps)); last_ts=ts
                _, _, row = direct_frame(renderer, detector, segmenter, mp, assets, save, bgr, i, ts, max_side)
                rows.append(row)
                print(f'SMOKE {i+1}/{frames}: {row["reason"]} | guard={row["guard_pass"]}', flush=True)
        finally:
            cap.release()
        ok = len(rows)==frames and all(r['rendered'] and r['guard_pass'] for r in rows)
        return dict(status='PORTABLE_SMOKE_PASS' if ok else 'PORTABLE_SMOKE_REVIEW_REQUIRED',
                    expected_frames=frames, source_start=start, rendered_frames=sum(r['rendered'] for r in rows),
                    all_rendered_guards_pass=ok, rows=rows, quality_parity_proven=False,
                    timing_scope='Smoke only, no webcam or performance claim')
    return callback


class LatestCamera:
    """One overwritten latest-frame slot; no Python queue of pending images."""
    def __init__(self, index, width=640, height=480):
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            self.cap.release(); raise RuntimeError(f'Cannot open camera index {index}')
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cv = threading.Condition(); self.stop = False; self.error = None
        self.slot = None; self.seq = -1
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        try:
            while not self.stop:
                ok, bgr = self.cap.read(); ts = time.monotonic()
                if not ok or bgr is None:
                    raise RuntimeError('Camera read failed')
                with self.cv:
                    self.seq += 1; self.slot = (self.seq, ts, bgr)
                    self.cv.notify_all()
        except Exception as e:
            with self.cv:
                self.error = str(e); self.cv.notify_all()
        finally:
            self.cap.release()

    def get(self, last, timeout=5.):
        end = time.monotonic()+timeout
        with self.cv:
            while not self.error and (self.slot is None or self.slot[0] <= last) and not self.stop:
                remaining = end-time.monotonic()
                if remaining<=0:
                    raise TimeoutError('No new camera frame')
                self.cv.wait(remaining)
            if self.error:
                raise RuntimeError(self.error)
            assert not self.stop and self.slot is not None
            seq, ts, bgr = self.slot
            return seq, ts, bgr.copy()

    def close(self):
        with self.cv:
            self.stop = True; self.cv.notify_all()
        self.thread.join(timeout=5.)
        return not self.thread.is_alive()


def camera_callback(index, frames, alignment_seconds):
    def callback(renderer, detector, segmenter, mp, assets, save, max_side):
        cam = LatestCamera(index); title='T14-2A Local CPU VTON (Q to stop)'
        rows = []; readiness = 0; ready = False; fid = 0; last_seq = -1; last_ts = -1
        t0 = time.monotonic(); deadline=t0+alignment_seconds
        measured_start=None; measured_end=None; stopped=False; shape=None; error=None; drops=0
        print('Camera opened. Step back so head, wrists and hips are visible. Hold 3 successful frames. Q/Esc stops.', flush=True)
        try:
            while len(rows)<frames+5:
                if not ready and time.monotonic()>=deadline:
                    break
                if ready and len(rows)==5:
                    measured_start=time.monotonic()
                seq, captured, bgr = cam.get(last_seq)
                dropped = max(0, seq-last_seq-1) if last_seq>=0 else 0
                last_seq=seq
                if shape is None:shape=bgr.shape
                assert bgr.shape==shape, 'Camera dimensions changed during session'
                start=time.monotonic()
                ts=max(last_ts+1, round((captured-t0)*1000)); last_ts=ts
                raw, result, row = direct_frame(renderer, detector, segmenter, mp, assets, save, bgr, fid, ts, max_side)
                fid+=1
                if not ready:
                    readiness = readiness+1 if row['rendered'] and row['guard_pass'] else 0
                status = ('VTON / guard PASS' if row['rendered'] else 'INPUT ONLY / '+row['reason'])
                label = (f'ALIGN {readiness}/3 | ' if not ready else f'FRAME {len(rows)+1}/{frames+5} | ')+status
                panel=np.concatenate((raw,result),axis=1)
                cv2.putText(panel,label,(8,20),cv2.FONT_HERSHEY_SIMPLEX,.48,(30,255,30) if row['rendered'] else (0,180,255),1,cv2.LINE_AA)
                cv2.imshow(title,panel)
                key=cv2.waitKey(1)&0xff
                end=time.monotonic()
                print(f'{label} | compute {row["compute_ms"]:.0f} ms',flush=True)
                if ready:
                    row.update(frame=len(rows), camera_sequence=seq, renderer_timestamp_ms=ts,
                               camera_slot_drops=dropped, capture_age_at_processing_ms=(start-captured)*1000,
                               capture_to_display_submit_ms=(end-captured)*1000)
                    rows.append(row); drops+=dropped
                    if len(rows)>5:measured_end=end
                elif readiness>=3:
                    ready=True
                    print('ALIGNMENT PASS - benchmark starts, first 5 attempts are warm-up.',flush=True)
                if key in (27, ord('q'), ord('Q')):
                    stopped=True;break
        except KeyboardInterrupt:
            stopped=True
        except Exception as e:
            error=f'{type(e).__name__}: {e}'
        finally:
            closed=cam.close()
            try:cv2.destroyAllWindows()
            except cv2.error:pass
        elapsed=(measured_end-measured_start) if measured_start is not None and measured_end is not None else 0.
        result=summarize(rows,elapsed)
        complete=ready and len(rows)==frames+5 and result['measured_rendered_frames']>0 and result['all_rendered_guards_pass'] and closed and not error
        result.update(status='LOCAL_CPU_ERROR' if error else 'LOCAL_CPU_BENCHMARK_REVIEW_REQUIRED' if complete else 'LOCAL_CPU_STOPPED' if stopped else 'LOCAL_ALIGNMENT_REQUIRED' if not ready else 'LOCAL_CPU_INCOMPLETE_REVIEW_REQUIRED',
                      readiness_pass=ready, requested_measured_frames=frames, warmup_frames=5,
                      camera_width=shape[1] if shape else None,camera_height=shape[0] if shape else None,
                      camera_thread_closed=closed, skipped_capture_slot_frames_after_alignment=drops,
                      error=error, rows=rows, timestamp_source='monotonic after local camera read; not sensor exposure time',
                      timing_scope='Local in-memory sequential processing; FPS includes skipped attempts and UI submission. Display latency ends after imshow/waitKey, not physical display. Frames overwritten in latest-slot are not render skips.',
                      comparison_scope='Different hardware and live frames from Colab; not a controlled A/B',
                      quality_parity_proven=False)
        return result
    return callback


def export_bundle():
    env = check_env()
    assert sha(REF/ENGINE)==ENGINE_SHA
    base=load_module(REF/ENGINE,'export_frozen_engine')
    source, videos, refs=base.preflight(); refs.update(base.verify_t13_preflight())
    assert sha(source)==SOURCE_SHA
    prior=json.loads((T14/'summary.json').read_text(encoding='utf-8'))
    assert prior['benchmark_complete'] and prior['rendered_frames']==12 and prior['all_rendered_guards_pass'] and prior['reference_files_unchanged']
    refs[str(T14/'summary.json')]=sha(T14/'summary.json')
    replay=source.parent
    assert sha(replay/'models/pose_landmarker_lite.task')==POSE_SHA
    segs=[p for p in (replay/'models').rglob('*') if p.is_file() and sha(p)==SEG_SHA]
    assert len(segs)==1, 'Expected exactly one frozen segmentation model in models/'
    assets=[replay/p for p in ASSETS]
    assert all(p.is_file() for p in assets), f'Missing required asset(s): {[str(p) for p in assets if not p.is_file()]}'
    out=ROOT/'T14_2_portable_cpu'/datetime.now().strftime('%Y%m%d_%H%M%S_%f'); out.mkdir(parents=True)
    print('Output directory:',out,flush=True)
    with tempfile.TemporaryDirectory(prefix='t14_portable_export_') as td:
        bundle=Path(td)/'VTON_CPU_T14_2A';bundle.mkdir()
        files={SCRIPT:Path(__file__).resolve(),ENGINE:REF/ENGINE,'replay/'+SOURCE:source}
        for p in [replay/'models/pose_landmarker_lite.task',segs[0],*assets]:
            files['replay/'+p.relative_to(replay).as_posix()]=p
        for rel,p in files.items():
            refs[str(p)]=sha(p)
            dst=bundle/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
        (bundle/'requirements.txt').write_text('\n'.join(requirement_lines())+'\n',encoding='utf-8')
        manifest=dict(revision='T14-2A',source_environment=env,files={p.relative_to(bundle).as_posix():sha(p) for p in bundle.rglob('*') if p.is_file()},
                      note='Windows package compatibility is unverified; use a fresh Python environment. No input videos or camera images are included.')
        write_json(bundle/'manifest.json',manifest);verified_bundle(bundle)
        smoke=out/'portable_smoke.json'
        cmd=[sys.executable,'-u',str(bundle/SCRIPT),'--smoke','--video',str(videos['pilot']),'--report',str(smoke)]
        subprocess.run(cmd,cwd=bundle,check=True)
        sm=json.loads(smoke.read_text(encoding='utf-8'))
        assert sm['status']=='PORTABLE_SMOKE_PASS' and sm['rendered_frames']==6 and sm['all_rendered_guards_pass']
        unchanged=all(Path(p).is_file() and sha(p)==h for p,h in refs.items())
        assert unchanged, 'Historical reference changed'
        # Recheck the allowlist after smoke. No scratch videos or previews in ZIP.
        verified_bundle(bundle)
        actual={p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        assert actual==set(manifest['files'])|{'manifest.json'}, actual
        for p in list(bundle.rglob('__pycache__')):
            if p.is_dir():shutil.rmtree(p)
        archive=Path(shutil.make_archive(str(out/'VTON_CPU_T14_2A'),'zip',root_dir=bundle.parent,base_dir=bundle.name))
    summary=dict(status='PORTABLE_CPU_BUNDLE_EXPORTED',zip=str(archive),zip_sha256=sha(archive),zip_bytes=archive.stat().st_size,
                 smoke_rendered_frames=sm['rendered_frames'],smoke_guard_pass=sm['all_rendered_guards_pass'],reference_files_unchanged=unchanged,
                 requirements=requirement_lines(),colab_environment=env,local_windows_tested=False,real_time_proven=False,
                 resolution_approved=False,quality_parity_proven=False,production_policy_changed=False,original_videos_packaged=False,
                 camera_images_saved=False,gpu_requested=False)
    write_json(out/'export_summary.json',summary)
    print('FINAL T14-2A EXPORT SUMMARY\n'+json.dumps(summary,indent=2),flush=True)
    return summary


def self_test():
    # Check in-memory hook result and skipped branch without a real model.
    global BASE, PENDING, PACKET
    rgb=np.zeros((8,10,3),np.uint8)
    BASE=types.SimpleNamespace(frame_id=lambda loc:loc['fid'], process_frame=lambda d,s,c:({'guard_pass':True},{'result_rgb':d['rgb']+1}))
    local=dict(fid=0,rgb=rgb,warped=rgb, p=rgb,a=rgb,core=rgb,hand=rgb,valid=rgb,out=rgb,_unified_started=time.perf_counter(),rec={'rendered':True})
    on_render(local,{'conf':np.zeros((8,10,6))},{},None);on_finish(local)
    assert PACKET['rendered'] and PACKET['guard_pass'] and np.array_equal(PACKET['result'],rgb+1)
    PACKET=None;local['fid']=1;local['rec']={'rendered':False,'reason':'test_skip'};on_finish(local)
    assert not PACKET['rendered'] and PACKET['reason']=='test_skip';PACKET=None;BASE=None
    # Test exact original main/run_clip call contract and model context cleanup.
    events=[]
    class Detector:
        def __enter__(self):events.append('detector_open');return self
        def __exit__(self,*a):events.append('detector_close')
    class Landmarker:
        @staticmethod
        def create_from_options(opts):assert opts=='pose_opts';return Detector()
    mp=types.SimpleNamespace(tasks=types.SimpleNamespace(vision=types.SimpleNamespace(PoseLandmarker=Landmarker)))
    renderer=types.SimpleNamespace(run_clip=lambda *a:None)
    old=renderer.run_clip
    def main(root, video, clips, stride, max_side, safe_preview):
        try:
            renderer.run_clip(video,0,1,stride,max_side,mp,'pose_opts','segmenter',(1,2,3,4,5),root,safe_preview)
            raise AssertionError('Legacy video loop unexpectedly resumed')
        finally:events.append('main_cleanup')
    renderer.main=main
    result=dispatch_main(renderer,Path('.'),Path('placeholder.mp4'),512,lambda *a:{'ok':True})
    assert result=={'ok':True} and renderer.run_clip is old and events==['detector_open','detector_close','main_cleanup']
    rows=[dict(rendered=True,guard_pass=True,reason='RENDERED',compute_ms=50) for _ in range(6)]+[dict(rendered=False,guard_pass=False,reason='skip',compute_ms=10)]
    s=summarize(rows,2.);assert s['measured_frames']==2 and s['measured_rendered_frames']==1 and s['rendered_fps']==.5 and s['response_fps']==1 and s['all_rendered_guards_pass']
    print('PASS: in-memory render/skip packets, dispatch/model cleanup, measured coverage/FPS; no real models or webcam tested')


def main():
    p=argparse.ArgumentParser(); modes=p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--export',action='store_true'); modes.add_argument('--self-test',action='store_true'); modes.add_argument('--smoke',action='store_true'); modes.add_argument('--webcam',action='store_true');modes.add_argument('--check',action='store_true')
    p.add_argument('--video',type=Path);p.add_argument('--camera',type=int,default=0);p.add_argument('--frames',type=int,default=60);p.add_argument('--max-side',type=int,choices=[512,768],default=512);p.add_argument('--alignment-seconds',type=int,default=120);p.add_argument('--report',type=Path)
    a=p.parse_args();folder=Path(__file__).resolve().parent
    if a.self_test:self_test();return
    if a.export:export_bundle();return
    if a.check:
        verified_bundle(folder);print(json.dumps(check_env(),indent=2));print('BUNDLE AND CPU ENVIRONMENT: PASS');return
    if a.smoke:
        assert a.video and a.video.is_file();result=run_bundle(folder,None,a.max_side,smoke_callback(a.video))
    else:
        assert 10<=a.frames<=600 and 15<=a.alignment_seconds<=300
        result=run_bundle(folder,None,a.max_side,camera_callback(a.camera,a.frames,a.alignment_seconds))
    report=a.report or folder/('local_cpu_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    write_json(report,result)
    print('FINAL T14-2A RESULT\n'+json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2),flush=True)
    print('Report:',report,flush=True)
    if a.smoke:assert result['status']=='PORTABLE_SMOKE_PASS'


if __name__=='__main__':main()
