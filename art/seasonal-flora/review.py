"""Review-only layout of previously finished 16 px PNGs. Never used as generation input."""
from pathlib import Path
import json, zipfile, hashlib, os, tempfile, zlib
from PIL import Image, ImageDraw, ImageFont
from finish import PLANTS, POINT, ROOT, STAGES, atomic_text, digest, manifest_entries, validate_pair

REVIEW=ROOT/'review'
assets={}
labels=['Dormant','Leafy','Budding','Full bloom','Fading','Cut flower']
groups={'wildflower':'Wildflowers','shrub':'Flowering shrubs','tall':'Tall flowers','ground':'Ground covers','aquatic':'Aquatic flowers'}
fonts=Path('/usr/share/fonts/truetype/liberation')
def font(which,size):return ImageFont.truetype(str(fonts/('Liberation'+which+'.ttf')),size)
title=font('Serif-Bold',50);heading=font('Sans-Bold',26);namefont=font('Sans-Bold',25);tiny=font('Mono-Regular',20);small=font('Sans-Regular',21);italic=font('Serif-Italic',23)
bg='#101e21';ivory='#f6f0dc';muted='#a6bcb1';accent='#efbf74';kind='#aadbab';cell='#263a3b';green='#203234'

def heading_area(width,height,section,right):
    board=Image.new('RGB',(width,height),bg);d=ImageDraw.Draw(board)
    d.text((46,30),'B E T T E R   C O N T E N T     /     B O T A N I C A L   S T U D I E S',font=tiny,fill=kind)
    d.text((45,61),section,font=title,fill=ivory)
    d.text((width-46,91),right,anchor='rm',font=tiny,fill=accent)
    d.line((45,136,width-45,136),fill='#42605b',width=2)
    return board,d

def put(board,d,key,x,y,size):
    if key not in assets:
        d.text((x+size//2,y+size//2),'·',anchor='mm',font=heading,fill='#506766');return
    with Image.open(ROOT/assets[key]['texture']) as im:
        im.load()
        if im.format != 'PNG' or im.size != (16,16) or im.mode != 'RGBA':
            raise ValueError(f'Invalid review texture for {key}')
        big=im.resize((size,size),POINT);board.paste(big,(x,y),big)

def save(board,path):
    tmp=path.with_suffix('.part-'+str(os.getpid()));board.save(tmp,format='PNG');tmp.replace(path)

def stage_sheet(rows,section,number):
    dest=REVIEW/(f'{number:02d}-'+rows[0][1]+'.png')
    stamp = ROOT/'.jobs/review'/(dest.stem+'.sha256')
    present = [(p[0], s, assets[p[0],s]['texture_sha256']) for p in rows for s in STAGES if (p[0],s) in assets]
    total, count = len(rows)*len(STAGES), len(present)
    if not count:
        dest.unlink(missing_ok=True)
        stamp.unlink(missing_ok=True)
        return None
    key = hashlib.sha256(json.dumps([digest(Path(__file__)), rows, section, number, present]).encode()).hexdigest()
    if dest.is_file() and stamp.is_file() and stamp.read_text() == f'{key} {digest(dest)}\n': return dest
    board,d=heading_area(1760,260+len(rows)*236,section,f'PLATE {number:02d}   /   {count:02d} OF {total} SPRITES')
    d.text((46,166),'Species',font=heading,fill=muted)
    for k,l in enumerate(labels):d.text((415+k*236,180),l,font=heading,anchor='mm',fill=accent if k==3 else ivory)
    for j,(slug,g,real,desc) in enumerate(rows):
        y=212+j*236
        titletext=slug.replace('_',' ').title();ref=real.capitalize()
        d.text((46,y+57),titletext,font=namefont.font_variant(size=min(25,int(25*244/namefont.getlength(titletext)))),fill=ivory)
        d.text((46,y+99),ref,font=italic.font_variant(size=min(23,int(23*244/italic.getlength(ref)))),fill=muted)
        d.text((46,y+150),f'{PLANTS.index(rows[j])+1:02d}  /  46',font=tiny,fill=kind)
        for k,s in enumerate(STAGES):
            x=302+k*236;d.rounded_rectangle((x,y,x+226,y+226),radius=10,fill=cell if k==3 else green)
            put(board,d,(slug,s),x+17,y+17,192)
    d.text((46,board.height-33),'16 × 16 px   /   12× nearest neighbour   /   Original art study, not installed',font=tiny,fill=muted)
    save(board,dest)
    atomic_text(stamp, f'{key} {digest(dest)}\n')
    return dest

def overview():
    board,d=heading_area(1888,1258,'The flowering collection',f'{sum(s=="bloom" for _,s in assets):02d} OF 46 MASTERS')
    for j,(slug,g,real,desc) in enumerate(PLANTS):
        x=43+225*(j%8);y=155+181*(j//8)
        d.rounded_rectangle((x,y,x+214,y+170),radius=9,fill=green)
        put(board,d,(slug,'bloom'),x+43,y+5,128)
        text=slug.replace('_',' ').title();label=small.font_variant(size=min(21,int(21*204/small.getlength(text))))
        d.text((x+107,y+150),text,anchor='mm',font=label,fill=ivory if (slug,'bloom') in assets else '#68807b')
    save(board,REVIEW/'00-bloom-index.png')

def validated_assets(root, entries, complete):
    for key, row in entries.items(): validate_pair(row, root, *key)
    if complete:
        for checksum in ('sha256', 'texture_sha256'):
            if len({row[checksum] for row in entries.values()}) != len(entries):
                raise ValueError(f'Duplicate complete bundle inputs for {checksum}')


def archive_matches(path, expected):
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(names) != len(expected) or set(names) != expected.keys(): return False
            for name, checksum in expected.items():
                with archive.open(name) as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != checksum: return False
        return True
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, zlib.error):
        return False


def ensure_bundle_pair(root, bundles):
    plans = []
    for basename, files, stored in bundles:
        expected = {path.relative_to(root).as_posix(): digest(path) for path in files}
        if len(expected) != len(files): raise ValueError(f'Duplicate members for {basename}')
        plans.append((root/basename, expected, stored))
    if all(archive_matches(path, expected) for path,expected,_ in plans): return False
    pending = []
    try:
        for path, expected, stored in plans:
            with tempfile.NamedTemporaryFile(dir=root, prefix='.'+path.name+'.', delete=False) as stream:
                temp = Path(stream.name)
            pending.append((temp,path))
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED) as archive:
                for name in expected: archive.write(root/name,name)
            if not archive_matches(temp, expected): raise ValueError(f'Inputs changed while writing {path}')
        for temp,path in pending: temp.replace(path)
    finally:
        for temp,_ in pending: temp.unlink(missing_ok=True)
    return True


def main():
    global assets
    assets = manifest_entries(ROOT)
    complete = len(assets) == len(PLANTS)*len(STAGES)
    validated_assets(ROOT, assets, complete)
    REVIEW.mkdir(exist_ok=True)
    n = 0
    for g,label in groups.items():
        members=[p for p in PLANTS if p[1]==g];step=3 if g=='ground' else 4
        for i in range(0,len(members),step):
            n += 1; stage_sheet(members[i:i+step],label,n)
    overview()
    if not complete: return
    meta = list(assets.values())
    shared = [ROOT/f for f in ('species.tsv','processing-manifest.json','stages.json','README.md','finish.py','individual.py','review.py') if (ROOT/f).is_file()]
    shared += [ROOT/a['prompt'] for a in meta]
    ensure_bundle_pair(ROOT, [
        ('flora-16px.zip',shared+[ROOT/a['texture'] for a in meta]+sorted(REVIEW.glob('*.png')),False),
        ('flora-originals.zip',shared+[ROOT/a['original'] for a in meta],True),
    ])


if __name__ == '__main__':
    main()
