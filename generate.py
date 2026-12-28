"""Compile the art catalogue and flowering calendar into Forge resources. No image generation."""
import csv
import json
import re
import shutil
from pathlib import Path

ART = Path('art/seasonal-flora')
OUT = Path('build/flora')
MOD = 'seasonal_blooms'
HABITATS = {
    'meadow': 'plains sunflower_plains meadow flower_forest midgard:clearing midgard:steppe',
    'wood': 'birch_forest forest dark_forest midgard:maple_forest midgard:autumnal_maple_forest midgard:aspen_forest midgard:autumnal_aspen_forest',
    'edge': 'forest meadow flower_forest midgard:forest_edge midgard:sparse_aspen_forest midgard:sparse_autumnal_aspen_forest',
    'cool': 'taiga old_growth_pine_taiga grove midgard:boreal_forest midgard:pine_forest midgard:sparse_pine_forest',
    'dry': 'savanna savanna_plateau windswept_savanna midgard:steppe midgard:xeric_shrubland',
    'warm': 'jungle sparse_jungle midgard:monsoon_forest midgard:subtropical_pine_forest',
    'marsh': 'swamp mangrove_swamp river midgard:riverbank',
    'pond': 'swamp mangrove_swamp river midgard:riverbank midgard:monsoon_forest',
}
STAGES = ['dormant', 'leafy', 'budding', 'bloom', 'fading']


def write(path, data):
    file = OUT / (path + '.json')
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(data, indent=2) + '\n')


def rows(path):
    with open(path, encoding='utf-8') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            yield row


def species_groups(path):
    art = {}
    for row in rows(path):
        name = row['slug']
        if name in art:
            raise ValueError(f'Duplicate art catalogue slug {name!r} in {path}')
        art[name] = row['group']
    return art


def generate():
    art = species_groups(ART / 'species.tsv')
    if OUT.exists():
        shutil.rmtree(OUT)
    assets, data = f'assets/{MOD}', f'data/{MOD}'
    for zone, ids in HABITATS.items():
        values = [{'id': b, 'required': False} if ':' in b else 'minecraft:' + b for b in ids.split()]
        write(f'{data}/tags/worldgen/biome/{zone}', {'values': values})
    lang, profiles = {}, {}
    for row in rows('flora.tsv'):
        name, habitat = row['slug'], row['habitat']
        form = art[name]
        start, end, rarity = (int(row[k]) for k in ('bloom_start', 'bloom_end', 'patch_rarity'))
        if (not re.fullmatch('[a-z_]+', name) or name in profiles or habitat not in HABITATS
                or not 1 <= start < end <= 8 or rarity < 1 or (form == 'aquatic') != (habitat == 'pond')):
            raise ValueError(row)
        profiles[name] = {'form': form, 'start': start, 'end': end}
        title = name.replace('_', ' ').title()
        lang[f'block.{MOD}.{name}'] = lang[f'block.{MOD}.picked_{name}'] = title
        lang[f'item.{MOD}.cut_{name}'] = 'Cut ' + title
        variants = {}
        for stage in STAGES + ['cut']:
            texture = f'block/flora/{name}/{stage}'
            dest = OUT / f'{assets}/textures/{texture}.png'
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ART / 'textures' / name / (stage + '.png'), dest)
            if stage == 'cut':
                continue
            variants[f'stage={STAGES.index(stage)}'] = {'model': f'{MOD}:block/{name}/{stage}'}
            write(f'{assets}/models/block/{name}/{stage}', {
                'parent': 'minecraft:block/cross', 'render_type': 'minecraft:cutout',
                'textures': {'cross': f'{MOD}:{texture}'}})
        for prefix in ['', 'picked_']:
            write(f'{assets}/blockstates/{prefix}{name}', {'variants': variants})
        for prefix, stage in [('', 'bloom'), ('cut_', 'cut')]:
            write(f'{assets}/models/item/{prefix}{name}', {'parent': 'minecraft:item/generated',
                'textures': {'layer0': f'{MOD}:block/flora/{name}/{stage}'}})
        key = f'{MOD}:{name}'
        write(f'{data}/worldgen/configured_feature/{name}', {'type': f'{MOD}:patch', 'config': {
            'to_place': {'type': 'minecraft:simple_state_provider', 'state': {'Name': key}}}})
        write(f'{data}/worldgen/placed_feature/{name}', {'feature': key, 'placement': [
            {'type': 'minecraft:rarity_filter', 'chance': rarity}, {'type': 'minecraft:in_square'},
            {'type': 'minecraft:heightmap', 'heightmap': 'WORLD_SURFACE_WG'}, {'type': 'minecraft:biome'}]})
        write(f'{data}/forge/biome_modifier/{name}', {'type': 'forge:add_features',
            'biomes': f'#{MOD}:{habitat}', 'features': key, 'step': 'vegetal_decoration'})
    if set(profiles) != set(art):
        raise ValueError('Missing calendars: ' + str(art.keys() - profiles.keys()))
    write(f'{data}/tags/blocks/plants', {'values': [
        f'{MOD}:{prefix}{name}' for name in profiles for prefix in ('', 'picked_')]})
    write('flora_catalogue', profiles)
    write(f'{assets}/lang/en_us', lang)
    (OUT / 'pack.mcmeta').write_text(json.dumps({'pack': {'pack_format': 15, 'description': 'Better Seasonal Flora'}}))


if __name__ == '__main__':
    generate()
