"""Mechanical processing only: blue key, nearest-neighbour crop, ground alignment. No painting."""
import csv, hashlib, json
from pathlib import Path
from PIL import Image, ImageChops
from individual import ROOT, STAGES, original

with (ROOT/'species.tsv').open() as stream:
    PLANTS = list(csv.reader(stream,delimiter='\t'))[1:]
assert len(PLANTS)==len({p[0] for p in PLANTS})==46
POINT = Image.Resampling.NEAREST

def digest(f): return hashlib.sha256(f.read_bytes()).hexdigest()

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

def process(plant,stage):
    name=plant[0];src=original(name,stage);dst=ROOT/'textures'/name/(stage+'.png');dst.parent.mkdir(exist_ok=True,parents=True)
    with Image.open(src) as raw:
        im=chroma(raw);size=raw.size
        corners=[im.getpixel((x,y))[-1] for x in (0,im.width-1) for y in (0,im.height-1)]
        if sum(corners)>255: raise ValueError('unexpected background: inspect original')
        out,info=sample(im,stage=='cut')
    pixels=out.getchannel('A').histogram()[255]
    if not (6<=pixels<=245):raise ValueError(f'unexpected opaque pixel count: {pixels}')
    if stage!='cut' and out.getbbox()[3]!=16: raise ValueError('floating base')
    log=ROOT/'.jobs'/name/(stage+'.source')
    meta={'species':name,'stage':stage,'original':str(src.relative_to(ROOT)),'native_id':Path(log.read_text().strip()).name,'sha256':digest(src),'size':size,'reference':None if stage=='bloom' else f'originals/{name}/bloom.png','prompt':f'prompts/{name}/{stage}.txt','texture':str(dst.relative_to(ROOT)),'opaque_pixels':pixels,**info}
    dest=dst.with_suffix('.tmp');out.save(dest,format='PNG');dest.replace(dst)
    meta['texture_sha256']=digest(dst)
    log.with_suffix('.json').write_text(json.dumps(meta,indent=2)+'\n')
    return meta

if __name__ == '__main__':
    for plant in PLANTS:
        for stage in STAGES:
            if original(plant[0],stage).is_file():process(plant,stage)
