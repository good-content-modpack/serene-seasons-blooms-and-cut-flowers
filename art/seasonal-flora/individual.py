"""Standalone native-Codex art jobs. One tool call, one image. No generated art via code."""
import json, os, re, shutil, signal, subprocess, threading, time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
STAGES = json.loads((ROOT/'stages.json').read_text())
STOP = threading.Event()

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

def save_native(log, out):
    text = log.read_text(errors='replace')
    matches = set(re.findall(r'/home/dev/\.codex(?:-local)?/generated_images/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+\.png', text))
    matches = [Path(p) for p in matches if Path(p).is_file()]
    if not matches:
        sid = re.search(r'^session id: ([a-f0-9-]{36})$',text,re.M)
        if sid:
            matches = list((Path.home()/'.codex-local/generated_images'/sid.group(1)).glob('exec-*.png'))
            if len(matches)==1: print('Confirm visual details for',out.name,sid.group(1),flush=True)
    if len(matches) != 1:
        if re.search('rate limit|usage limit|quota|please try again in|limit reached|not logged in|failed to refresh token|out of credits', text, re.I): STOP.set()
        raise RuntimeError(f'{len(matches)} native paths, check {log.relative_to(ROOT)}')
    source = matches[0]
    with Image.open(source) as im:
        if im.format != 'PNG' or min(im.size)<256: raise ValueError('Not an original PNG')
        im.verify()
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp = out.with_suffix('.part')
    shutil.copyfile(source,tmp);tmp.replace(out)
    log.with_suffix('.source').write_text(str(source)+'\n')

def generate(plant, stage):
    name=plant[0];out=original(name,stage)
    if out.exists(): return out
    if STOP.is_set() or (ROOT/'.pause').exists(): raise RuntimeError('paused')
    prompt=ROOT/'prompts'/name/(stage+'.txt');prompt.parent.mkdir(parents=True,exist_ok=True)
    log=ROOT/'.jobs'/name/(stage+'.log');log.parent.mkdir(parents=True,exist_ok=True)
    if not log.exists():
        p=prompt_for(plant,stage);prompt.write_text(p)
        cmd=['codex','exec','--skip-git-repo-check','--ephemeral','-s','read-only']
        if stage!='bloom':
            master=original(name,'bloom');assert master.is_file()
            cmd+=['--image',str(master)]
        request='Use the built-in native image_gen tool exactly once to produce ONE original PNG'+(' using the attached image as the reference input' if stage!='bloom' else '')+'. No shell, scripts, other tools, or paid API fallback. If the PNG exists return ONLY its absolute path even if an edit looks imperfect; the user will review it. If no file was generated report the specific error. Exact prompt:\n'+p
        print(time.strftime('%T'), 'start', name, stage, flush=True)
        with log.open('x') as stream:
            process=subprocess.Popen(cmd+['--',request],stdout=stream,stderr=stream,cwd=ROOT,stdin=subprocess.DEVNULL,start_new_session=True)
            try: process.wait(timeout=420)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGTERM);process.wait(timeout=30);raise
    save_native(log,out)
    print(time.strftime('%T'), 'saved', name, stage,flush=True)
    return out
