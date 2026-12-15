"""Run the approved original-art list only. Resume with the same command; never duplicate a job."""
import concurrent.futures as cf, fcntl, json, os, time, traceback, subprocess, sys
from individual import ROOT, generate, original, STAGES, STOP
from finish import PLANTS, process

os.chdir(ROOT)
lock=open('.jobs/lock','a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
(ROOT/'.jobs/pid').write_text(str(os.getpid())+'\n')
failures={}; attempted=set();detached=False

def publish(state):
    assets=[];done=[];left=[]
    for plant in PLANTS:
        name=plant[0];stages=[]
        for stage in STAGES:
            meta=ROOT/'.jobs'/name/(stage+'.json')
            if meta.exists():
                assets.append(json.loads(meta.read_text()));stages.append(stage)
        if len(stages)==6:done.append(name)
        else:left.append(f'{name}: {len(stages)}/6')
    total=sum(original(p[0],s).is_file() for p in PLANTS for s in STAGES)
    report=f'{state} | {total}/276 individual originals | {len(assets)}/276 processed | {len(done)}/46 complete species | {len(failures)} flagged jobs\n'
    print(time.strftime('%T'),report.strip(),flush=True)
    info={'generator':'Codex native image generation, one file per request; each edit references its own species full-bloom master','processing':'See finish.py: chroma key and nearest-neighbour sample from source crop, then transparent canvas alignment only. Coordinates right/bottom exclusive.','assets':assets}
    for file,content in [('processing-manifest.json',json.dumps(info,indent=2)+'\n'),('STATUS.txt',report+'\nCompleted:\n'+'\n'.join(done)+'\n\nOutstanding:\n'+'\n'.join(left)+'\n\nFlagged jobs:\n'+'\n'.join(f'{k}: {v}' for k,v in failures.items())+'\n')]:
        tmp=ROOT/'.jobs'/file;tmp.write_text(content);tmp.replace(ROOT/file)
    if (ROOT/'review.py').exists():
        proc=subprocess.run([sys.executable,'review.py'],cwd=ROOT,timeout=120)
        if proc.returncode:print('review generation error',flush=True)
    return len(assets)

# Serial postprocessing keeps manifests consistent. The capped pool runs native image requests only.
for p in PLANTS:
    for stage in STAGES:
        if original(p[0],stage).exists():
            attempted.add((p[0],stage))
            try:
                label=ROOT/'.jobs'/p[0]/(stage+'.json')
                tex=ROOT/'textures'/p[0]/(stage+'.png')
                if not (tex.is_file() and label.exists() and label.stat().st_mtime >= original(p[0],stage).stat().st_mtime):process(p,stage)
            except Exception as ex: failures[p[0]+'/'+stage]=str(ex)
publish('Started')
active={};consecutive=0
with cf.ThreadPoolExecutor(4) as pool:
    while True:
        if (ROOT/'.pause').exists() or consecutive>=3: STOP.set()
        if not STOP.is_set():
            for p in PLANTS:
                name=p[0]
                for stage in ['bloom','leafy','budding','fading','dormant','cut']:
                    if len(active)>=4: break
                    if (name,stage) in attempted:continue
                    if stage!='bloom' and (not original(name,'bloom').exists() or name+'/bloom' in failures):break
                    attempted.add((name,stage));active[pool.submit(generate,p,stage)]=(p,stage)
                if len(active)>=4:break
        if not active:break
        results,_=cf.wait(active,return_when=cf.FIRST_COMPLETED)
        for task in results:
            p,stage=active.pop(task)
            try:
                task.result();process(p,stage);consecutive=0
            except Exception as ex:
                failures[p[0]+'/'+stage]=str(ex);traceback.print_exc();consecutive+=1
                if consecutive>=3:STOP.set()
        publish('Pausing' if STOP.is_set() else 'Running')
publish('Paused' if STOP.is_set() else 'Finished with gaps' if failures else 'Complete')
