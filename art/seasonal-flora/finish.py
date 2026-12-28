"""Mechanical processing only: blue key, nearest-neighbour crop, ground alignment. No painting."""
import csv, hashlib, json, re, tempfile
from pathlib import Path
from PIL import Image, ImageChops
from individual import ROOT, STAGES


def read_species(path):
    plants, seen = [], set()
    with path.open(encoding='utf-8', newline='') as stream:
        for line, row in enumerate(list(csv.reader(stream, delimiter='\t'))[1:], 2):
            if len(row) != 4 or not re.fullmatch('[a-z_]+', row[0]):
                raise ValueError(f'Malformed plant slug or columns at {path}:{line}')
            if row[0] in seen:
                raise ValueError(f'Duplicate plant slug {row[0]!r} at {path}:{line}')
            seen.add(row[0]); plants.append(row)
    if len(plants) != 46:
        raise ValueError(f'Expected 46 unique plants in {path}, found {len(plants)}')
    return plants


PLANTS = read_species(ROOT/'species.tsv')
POINT = Image.Resampling.NEAREST


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix='.'+path.name+'.', delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(text)
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def asset_paths(root, name, stage):
    return (root/'originals'/name/(stage+'.png'), root/'textures'/name/(stage+'.png'), root/'prompts'/name/(stage+'.txt'))


def validate_identity(meta, root, name, stage):
    src, texture, prompt = asset_paths(root, name, stage)
    if (not isinstance(meta, dict) or meta.get('species') != name or meta.get('stage') != stage
            or any(meta.get(field) != path.relative_to(root).as_posix()
                   for field, path in (('original', src), ('texture', texture), ('prompt', prompt)))
            or not all(isinstance(meta.get(key), str) and re.fullmatch('[0-9a-f]{64}', meta[key])
                       for key in ('sha256', 'texture_sha256'))
            or not isinstance(meta.get('native_id'), str) or Path(meta['native_id']).name != meta['native_id']
            or not meta['native_id'].endswith('.png')
            or meta.get('reference') != (None if stage == 'bloom' else f'originals/{name}/bloom.png')):
        raise ValueError(f'Invalid provenance row for {name}/{stage}')


def manifest_entries(root):
    path = root/'processing-manifest.json'
    if not path.exists(): return {}
    rows = json.loads(path.read_text(encoding='utf-8'))['assets']
    if not isinstance(rows, list): raise ValueError('Manifest assets must be a list')
    allowed = {(p[0], stage) for p in PLANTS for stage in STAGES}
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(field), str) for field in ('species', 'stage')):
            raise ValueError('Invalid manifest asset identity')
        key = row['species'], row['stage']
        if key not in allowed or key in result: raise ValueError(f'Unknown or duplicate manifest stage {key}')
        validate_identity(row, root, *key)
        result[key] = row
    return result


def validate_pair(meta, root, name, stage):
    validate_identity(meta, root, name, stage)
    src, tex, _ = asset_paths(root, name, stage)
    if not src.is_file() or not tex.is_file() or digest(src) != meta['sha256'] or digest(tex) != meta['texture_sha256']:
        raise ValueError(f'Missing or changed art pair {name}/{stage}')
    with Image.open(tex) as im:
        if im.format != 'PNG' or im.mode != 'RGBA' or im.size != (16, 16):
            raise ValueError(f'Not a 16×16 RGBA PNG: {tex}')
        im.load()
    return meta


def source_id(root, name, stage, sha, approved):
    marker = root/'.jobs'/name/(stage+'.source')
    if marker.is_file():
        value = Path(marker.read_text(encoding='utf-8').strip()).name
        if value.endswith('.png'): return value
        raise ValueError(f'Invalid native source marker {marker}')
    if approved is not None:
        validate_identity(approved, root, name, stage)
        if approved['sha256'] == sha: return approved['native_id']
    raise ValueError(f'No matching source marker or archived provenance for {name}/{stage}')

def chroma(im):
    rgba=im.convert('RGBA');r,g,b,a=rgba.split()
    strong=ImageChops.subtract(b,ImageChops.lighter(r,g)).point(lambda x:255 if x>=95 else 0)
    bright=b.point(lambda x:255 if x>=140 else 0)
    blue=ImageChops.multiply(strong,bright)
    key=ImageChops.subtract(a,blue).point(lambda x:255 if x>=128 else 0)
    rgba.putalpha(key)
    return rgba

def quality(img, cut):
    # Choose a sampling offset that avoids severing narrow stems. Nothing is filled in.
    opaque={(k%16,k//16) for k,p in enumerate(img.getchannel('A').get_flattened_data()) if p}
    if not opaque: return -1e5, 0
    last=max(y for x,y in opaque);bottom=[x for x,y in opaque if y==last]
    points=len(opaque);sizes=[]
    while opaque:
        stack=[opaque.pop()];size=0
        while stack:
            x,y=stack.pop();size+=1
            for i in range(x-1,x+2):
                for j in range(y-1,y+2):
                    if (i,j) in opaque:
                        opaque.remove((i,j));stack.append((i,j))
        sizes.append(size)
    score= -5*(len(sizes)-1)-1.5*(points-max(sizes))
    if not cut: score-=.7*abs(sum(bottom)/len(bottom)-7.5)
    score-=sum(3 for r,g,b,a in img.get_flattened_data() if a and b>max(g,r)+20 and min(g,r)<65)
    return score,len(sizes)

def sample(im,cut=False):
    width,height=im.size
    box=im.getbbox()
    if not box: raise ValueError('empty original')
    left,top,right,bottom=box
    # Retain authored scale. Sample nearby integer crop origins, then anchor on the last opaque row.
    scale=max(width,height)/16
    base=round(scale*.30)
    best=None
    for shift in [0,base,base//2,base*3//2]:
        for dx in [0,-base//2,base//2,-base,base]:
            for dy in [0,-base//2,base//2,-base,base]:
                crop=(dx+shift,dy+shift,width+dx-shift,height+dy-shift)
                if crop[0]>left+scale*.23 or crop[1]>top+scale*.23 or crop[2]<right-scale*.23 or crop[3]<bottom-scale*.23: continue
                # Nearest-neighbour transform maps only existing pixels; outside the source is transparent.
                x,y,u,v=crop
                candidate=im.transform((16,16),Image.Transform.AFFINE,((u-x)/16,0,x,0,(v-y)/16,y),resample=POINT)
                bb=candidate.getbbox()
                if not bb:continue
                score,components=quality(candidate,cut)
                score-=.25*(abs(dx)+abs(dy)+shift)/scale
                score-=.9*abs(bb[3]-bb[1]-(bottom-top)/scale)+.8*abs(bb[2]-bb[0]-(right-left)/scale)
                if best is None or score>best[0]:best=(score,candidate,crop,components)
    if best is None: raise ValueError('no viable sprite crop')
    _,sprite,crop,components=best
    l,t,r,b=sprite.getbbox(); yoffset=16-b if not cut else (16-b+t)//2-t
    out=Image.new('RGBA',(16,16));out.paste(sprite,(0,yoffset),sprite.getchannel('A'))
    return out,{'source_bounds':box,'crop_ltrb':crop,'move_y_px':yoffset,'components':components}

def process(plant, stage, *, root=ROOT, approved=None):
    name = plant[0]
    src, dst, prompt = asset_paths(root, name, stage)
    sha = digest(src)
    native_id = source_id(root, name, stage, sha, approved)
    with Image.open(src) as raw:
        im=chroma(raw);size=raw.size
        corners=[im.getpixel((x,y))[-1] for x in (0,im.width-1) for y in (0,im.height-1)]
        if sum(corners)>255: raise ValueError('unexpected background: inspect original')
        out,info=sample(im,stage=='cut')
    pixels=out.getchannel('A').histogram()[255]
    if not (6<=pixels<=245):raise ValueError(f'unexpected opaque pixel count: {pixels}')
    if stage!='cut' and out.getbbox()[3]!=16: raise ValueError('floating base')
    if sha != digest(src): raise ValueError(f'Original changed while processing {src}')
    meta={'species':name,'stage':stage,'original':src.relative_to(root).as_posix(),'native_id':native_id,'sha256':sha,'size':size,'reference':None if stage=='bloom' else f'originals/{name}/bloom.png','prompt':prompt.relative_to(root).as_posix(),'texture':dst.relative_to(root).as_posix(),'opaque_pixels':pixels,**info}
    dst.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='.'+dst.name+'.', delete=False) as stream:
        dest = Path(stream.name)
        try:
            out.save(stream, format='PNG')
            stream.close()
            meta['texture_sha256'] = digest(dest)
            dest.replace(dst)
        finally:
            dest.unlink(missing_ok=True)
    atomic_text(root/'.jobs'/name/(stage+'.json'), json.dumps(meta,indent=2)+'\n')
    return meta

if __name__ == '__main__':
    baseline = manifest_entries(ROOT)
    for plant in PLANTS:
        for stage in STAGES:
            if asset_paths(ROOT,plant[0],stage)[0].is_file():
                process(plant,stage,approved=baseline.get((plant[0],stage)))
