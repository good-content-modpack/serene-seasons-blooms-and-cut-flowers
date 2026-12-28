"""Run the approved original-art list only. Resume with the same command; never duplicate a job."""
import concurrent.futures as cf
import fcntl
import json
import os
import subprocess
import sys
import time
import traceback

from individual import ROOT, STAGES, STOP, RecoveryBlocked, generate
from finish import PLANTS, asset_paths, atomic_text, digest, manifest_entries, process, source_id, validate_pair


def recover_pair(root, plant, stage, approved):
    """A torn label is local metadata loss, not permission to request a new original."""
    name = plant[0]
    label = root/'.jobs'/name/(stage+'.json')
    try:
        cached = json.loads(label.read_text(encoding='utf-8'))
        validate_pair(cached, root, name, stage)
        if cached['native_id'] == source_id(root, name, stage, cached['sha256'], approved):
            return cached
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if approved is not None:
        try:
            validate_pair(approved, root, name, stage)
            atomic_text(label, json.dumps(approved,indent=2)+'\n')
            return approved
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return process(plant, stage, root=root, approved=approved)


def master_ready(root, verified, name, stage):
    if stage == 'bloom': return True
    master = verified.get((name,'bloom'))
    try:
        source = asset_paths(root,name,'bloom')[0]
        return master is not None and source.is_file() and digest(source) == master['sha256']
    except OSError:
        return False


def publish(root, state, baseline, verified, failures, stamps=None):
    stamps = {} if stamps is None else stamps
    ready = {}
    for key, meta in verified.items():
        try:
            files = asset_paths(root,*key)[:2]
            states = [path.stat() for path in files]
            stamp = tuple((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in states)
            if stamps.get(key) != stamp:
                validate_pair(meta, root, *key)
                stamps[key] = stamp
            ready[key] = meta
        except (OSError, ValueError, KeyError, TypeError) as failure:
            failures['/'.join(key)] = str(failure)
    missing = baseline.keys() - ready.keys()
    if missing:
        raise ValueError(f'Refusing to replace committed provenance with missing/unverified stage(s): {sorted(missing)}')
    rows = [ready[(p[0],s)] for p in PLANTS for s in STAGES if (p[0],s) in ready]
    done, left = [], []
    for name, *_ in PLANTS:
        count = sum((name,s) in ready for s in STAGES)
        if count == len(STAGES): done.append(name)
        else: left.append(f'{name}: {count}/{len(STAGES)}')
    total = sum(asset_paths(root,p[0],s)[0].is_file() for p in PLANTS for s in STAGES)
    report = (f'{state} | {total}/276 individual originals | {len(rows)}/276 processed | '
              f'{len(done)}/46 complete species | {len(failures)} flagged jobs\n')
    print(time.strftime('%T'),report.strip(),flush=True)
    info = {'generator':'Codex native image generation, one file per request; each edit references its own species full-bloom master',
            'processing':'See finish.py: chroma key and nearest-neighbour sample from source crop, then transparent canvas alignment only. Coordinates right/bottom exclusive.',
            'assets':rows}
    atomic_text(root/'processing-manifest.json', json.dumps(info,indent=2)+'\n')
    atomic_text(root/'STATUS.txt', report+'\nCompleted:\n'+'\n'.join(done)+'\n\nOutstanding:\n'+'\n'.join(left)
                +'\n\nFlagged jobs:\n'+'\n'.join(f'{k}: {v}' for k,v in failures.items())+'\n')
    if (root/'review.py').is_file():
        proc = subprocess.run([sys.executable,'review.py'],cwd=root,timeout=120)
        if proc.returncode: print('review generation error',flush=True)
    return len(rows)


def main():
    jobs = ROOT/'.jobs'
    jobs.mkdir(exist_ok=True)
    with (jobs/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        atomic_text(jobs/'pid',str(os.getpid())+'\n')
        run()


def run():
    baseline = manifest_entries(ROOT)
    verified, failures, attempted, stamps = {}, {}, set(), {}
    for p in PLANTS:
        for stage in STAGES:
            key = p[0],stage
            if asset_paths(ROOT,*key)[0].is_file():
                attempted.add(key)
                try:
                    verified[key] = recover_pair(ROOT, p, stage, baseline.get(key))
                except Exception as failure:
                    failures['/'.join(key)] = str(failure)
    # Never launch another art job if previously accepted source material is missing.
    publish(ROOT,'Started',baseline,verified,failures,stamps)
    active, consecutive = {}, 0
    with cf.ThreadPoolExecutor(4) as pool:
        while True:
            if (ROOT/'.pause').exists() or consecutive>=3: STOP.set()
            if not STOP.is_set():
                for p in PLANTS:
                    name = p[0]
                    for stage in ['bloom','leafy','budding','fading','dormant','cut']:
                        if len(active)>=4: break
                        if (name,stage) in attempted: continue
                        if not master_ready(ROOT,verified,name,stage): break
                        attempted.add((name,stage)); active[pool.submit(generate,p,stage)] = (p,stage)
                    if len(active)>=4: break
            if not active: break
            results,_ = cf.wait(active,return_when=cf.FIRST_COMPLETED)
            for task in results:
                p,stage = active.pop(task)
                key = p[0],stage
                try:
                    task.result()
                    verified[key] = process(p,stage,approved=baseline.get(key))
                    consecutive = 0
                except RecoveryBlocked as failure:
                    failures['/'.join(key)] = str(failure)
                    # Stale logs remain reserved, but do not consume the fresh-failure budget.
                except Exception as failure:
                    failures['/'.join(key)] = str(failure)
                    traceback.print_exc(); consecutive += 1
                    if consecutive>=3: STOP.set()
            publish(ROOT,'Pausing' if STOP.is_set() else 'Running',baseline,verified,failures,stamps)
    incomplete = len(verified) != len(PLANTS)*len(STAGES)
    publish(ROOT,'Paused' if STOP.is_set() else 'Finished with gaps' if failures or incomplete else 'Complete',baseline,verified,failures,stamps)


if __name__ == '__main__':
    main()
