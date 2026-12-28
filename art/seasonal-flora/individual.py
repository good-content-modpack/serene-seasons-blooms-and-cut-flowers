"""Standalone native-Codex art jobs. One tool call, one image. No generated art via code."""
import json, os, re, shutil, signal, subprocess, tempfile, threading, time, uuid
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
STAGES = json.loads((ROOT/'stages.json').read_text())
STOP = threading.Event()


class RecoveryBlocked(RuntimeError):
    """An old log without an attributable output, not a new model failure."""


def original(name, stage):
    return ROOT/'originals'/name/(stage+'.png')

def prompt_for(plant, stage):
    name, category, inspiration, desc = plant
    title = name.replace('_',' ').title()
    group = {
        'wildflower': 'One small rooted wildflower, single plant only, stem base centered.',
        'shrub': 'One broad low woody shrub; a few thick warm umber branching stems visibly meeting at the bottom center; airy layers of chunky green foliage. Compact rounded and irregular crown, slightly wider than tall.',
        'tall': 'One tall slender cottage garden flower; unmistakable vertical silhouette reaching almost the full height of the square. Strong central stalk, leaves reaching out to the sides. Not a shrub.',
        'ground': 'One low, spreading ground-cover plant, compact and about twice as wide as tall, many leaves hugging the base. Flat front elevation of a single low clump, NOT a grass tile.',
        'aquatic': 'One simplified aquatic flowering plant, isolated without any water or reflections, clearly readable on a cutout. Slightly elevated front view reveals the floating foliage.'
    }
    style = ('Square 1:1 canvas. ONE isolated chunky pixel art sprite for a voxel survival game. Design for actual 16 by 16 pixel readability: very bold hard-edged pixel clusters, stems at least one sixteenth of the image width, few details, deliberate square stair steps, harmonized limited palette, light from upper left and deep green shadows. No realism, tiny linework, black outlines, gradients, effects, 3D, pot, soil, ground line, shadow, grid, frame, lettering or extra objects. Perfectly uniform solid pure electric blue #0000FF chroma-key background including holes between leaves. No royal blue on the subject. Entire sprite is visible, never clipped. No other views, no comparison, no sheet.')
    if stage == 'bloom':
        return f'A SINGLE original flat 2D pixel-art game texture of {title}, a fanciful variation on {inspiration}, in full bloom. {desc} {group[category]} The largest dimension of the plant fills 90 percent of the square, with about 5 percent empty blue margin underneath. {style}\n'
    instruction = STAGES[stage]
    if (name, stage)==('mistwing_orchid','budding'):
        return 'Use the reference to depict the same small orchid BEFORE ANY petals have developed. Preserve the entire green plant below the flower, from the bottom through its branching leaves and upright stem. Delete the full upper turquoise butterfly silhouette, leaving empty solid blue background around ONE narrow pointed GREEN teardrop bud centered at the top of the stem (just two pixels wide at 16px scale). Show ONLY a tiny pale aqua tip peeking out of this upright bud. Absolutely no wing shapes, no arms, no petals. ' + style + '\n'
    if (name,stage)==('plumknock','dormant'):
        return 'Edit the supplied allium into its short winter resting state. Completely REMOVE the spherical flower head AND the tall stalk; the upper half of the picture must be entirely bare #0000ff. Leave the existing two ribbon leaves near the base only, shriveled and curled over, amber and russet brown, with a short, thick central brown stub. No big round shape of any kind. Preserve scale and bottom anchor. ' + style + '\n'
    if (name,stage)==('copper_broom','dormant'):
        return 'Edit this supplied shrub to a bold winter silhouette, keeping the three arching branches in the same arrangement. ALL branch stems are very thick and fully connected like a chunky candelabra. Make every stem at least one tenth of the width of the square. Dark warm brown with golden ochre edge highlights. Three or four curled copper leaves near the fork. No bloom, buds or greenery. Large simple stepped pixel clusters, no fine twigs. ' + style + '\n'
    if stage=='leafy':
        short = 'Remove the long central stalk too. JUST the two curved, ribbon-like basal leaves and a small new leaf coming up from the ground. The top two thirds of the canvas should be EMPTY BLUE.' if name=='plumknock' else 'Make the top portion above the highest remaining leaves EMPTY BLUE. Where the blossoms had been there is now only blue background.'
        return f'Edit this reference image of {title} into a clean non-flowering green foliage base. Retain the original low leaves, their exact arrangement and rooting position. Completely ERASE the whole flower heads, buds, and the portions of flower stalks projecting up beyond the leafy base. {short} Do not replace a flower with a green ball, bud, knob, leafy clump, or green version of the same shape. Fresh green leaves only, no blooms or round flower heads. {style}\n'
    if stage == 'dormant' and category == 'shrub':
        instruction = ('Winter dormancy. Keep the exact main woody stem, add bare branching tips in rich cocoa and golden brown with a few curled dry copper leaves still attached. No blossoms, berries, colorful buds or green. The woody form is still full height.')
    if stage == 'dormant' and category == 'aquatic':
        instruction = 'Winter dormancy. Keep the same aquatic base, replace the bloom and bright green foliage with a very low cluster of curling bronze and ochre resting leaves. No flower or bud, water, reflections or soil.'
    if stage == 'fading' and name == 'honeywheel':
        instruction = 'Replace the flower with one fluffy round ivory dandelion seed puff with tiny bronze seed flecks. Olive leaves with curling ochre tips, same stem, no yellow petals.'
    if stage == 'cut':
        return f'Use the supplied {title} full-bloom PNG as the exact species reference for a NEW matching single cut-flower item sprite. Preserve the original petal silhouette, center, palette and chunky pixel scale. {instruction} {style}\n'
    return f'Edit the supplied full-bloom {title} sprite into ONE alternate seasonal version. The input image is the master: keep the exact pixel-art style, plant identity, camera, canvas, foliage arrangement, thickness and positions of stems wherever possible. Keep root and ground anchor at exactly the same bottom center coordinates and same scale. Do NOT enlarge to fill vacated space. ONLY make these changes: {instruction} {style}\n'

def native_image_roots():
    configured = os.environ.get('CODEX_HOME')
    homes = (Path(configured).expanduser(),) if configured else (Path.home()/'.codex', Path.home()/'.codex-local')
    return tuple(dict.fromkeys(home.resolve()/'generated_images' for home in homes))


def native_paths(text):
    roots = native_image_roots()
    session_name = r'[a-zA-Z0-9_-]+'
    file_name = r'[a-zA-Z0-9_-]+\.png'
    separator = re.escape(os.sep)

    def owned(path, root):
        # The log can suggest a name, but cannot authorize following a link or reading outside the native root.
        try:
            relative = path.relative_to(root)
            return len(relative.parts) == 2 and path.resolve(strict=True) == path and path.is_file()
        except (OSError, RuntimeError, ValueError):
            return False

    direct = {path for root in roots for raw in re.findall(
        r'(?<![\w./\\-])' + re.escape(str(root)) + separator + session_name + separator + file_name
        + r'(?![\w./\\-])', text)
        if owned(path := Path(raw), root)}
    if direct:
        return direct
    session = re.search(r'^session id: ([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$', text, re.M)
    if not session:
        return set()
    return {path for root in roots for path in (root/session.group(1)).glob('*.png')
            if re.fullmatch(file_name, path.name) and owned(path, root)}


def save_native(log, out, *, current_attempt=False):
    text = log.read_text(errors='replace')
    matches = native_paths(text)
    if len(matches) != 1:
        if current_attempt and re.search('rate limit|usage limit|quota|please try again in|limit reached|not logged in|failed to refresh token|out of credits', text, re.I):
            STOP.set()
        failure = RuntimeError if current_attempt else RecoveryBlocked
        raise failure(f'{len(matches)} native paths, check {log}')
    source = next(iter(matches))
    with Image.open(source) as im:
        if im.format != 'PNG' or min(im.size)<256: raise ValueError('Not an original PNG')
        im.verify()
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp = out.with_suffix('.part')
    marker = log.with_suffix('.source')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=marker.parent, prefix='.source-', delete=False) as stream:
        marker_temp = Path(stream.name)
        try:
            shutil.copyfile(source, tmp)
            stream.write(str(source)+'\n')
            stream.close()
            marker_temp.replace(marker)
            tmp.replace(out)
        finally:
            marker_temp.unlink(missing_ok=True)
            tmp.unlink(missing_ok=True)


def wait_native(process):
    try:
        process.wait(timeout=420)
    except subprocess.TimeoutExpired:
        def signal_group(sig):
            try: os.killpg(process.pid, sig)
            except ProcessLookupError: pass
        signal_group(signal.SIGTERM)
        deadline = time.monotonic() + 30
        try:
            # Observe exit without reaping the leader: its PID pins our session's group
            # identity while we finish descendants that might have ignored TERM.
            while time.monotonic() < deadline:
                if os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None:
                    break
                time.sleep(.1)
        except ChildProcessError:
            pass  # An already reaped child no longer proves process-group ownership.
        else:
            signal_group(signal.SIGKILL)
        process.wait()
        raise

def generate(plant, stage):
    name=plant[0];out=original(name,stage)
    if out.is_file(): return out
    if out.exists(): raise ValueError(f'Original output is not a file: {out}')
    if STOP.is_set() or (ROOT/'.pause').exists(): raise RuntimeError('paused')
    master = original(name, 'bloom') if stage != 'bloom' else None
    if master is not None and not master.is_file(): raise ValueError(f'Missing full-bloom reference file: {master}')
    prompt=ROOT/'prompts'/name/(stage+'.txt');prompt.parent.mkdir(parents=True,exist_ok=True)
    log=ROOT/'.jobs'/name/(stage+'.log');log.parent.mkdir(parents=True,exist_ok=True)
    current_attempt = False
    if not log.exists():
        p=prompt_for(plant,stage);prompt.write_text(p)
        cmd=['codex','exec','--skip-git-repo-check','--ephemeral','-s','read-only']
        if master is not None:
            cmd+=['--image',str(master)]
        request='Use the built-in native image_gen tool exactly once to produce ONE original PNG'+(' using the attached image as the reference input' if stage!='bloom' else '')+'. No shell, scripts, other tools, or paid API fallback. If the PNG exists return ONLY its absolute path even if an edit looks imperfect; the user will review it. If no file was generated report the specific error. Exact prompt:\n'+p
        print(time.strftime('%T'), 'start', name, stage, flush=True)
        launch_failure = None
        with log.open('x') as stream:
            try:
                process = subprocess.Popen(cmd+['--',request], stdout=stream, stderr=stream, cwd=ROOT,
                                           stdin=subprocess.DEVNULL, start_new_session=True)
            except OSError as failure:
                # Popen did not launch an executable. Preserve this receipt but permit a later retry.
                stream.write(f'Native tool did not start: {failure}\n')
                launch_failure = failure
            else:
                current_attempt = True
                wait_native(process)
        if launch_failure is not None:
            log.replace(log.with_suffix(f'.launch-failed-{uuid.uuid4()}.log'))
            raise launch_failure
    save_native(log,out,current_attempt=current_attempt)
    print(time.strftime('%T'), 'saved', name, stage,flush=True)
    return out
