# Seasonal flora • standalone art study

Original pixel-art studies for 46 plants inspired by real species, with names, colors and forms altered for Better Content. No game registration, world generation, use as an installed resource pack, or harvesting behaviour is included. This set does not use textures extracted from other mods.

## Review

- `STATUS.txt` reports individual jobs, completed species and exceptions in the working directory.
- `review/00-bloom-index.png` indexes the flowering masters. Numbered plates show the six independent outputs per species at 12× magnification. A dot means an output is not ready. These boards are assembled **after** processing and never serve as image-generation input.
- `textures/<species>/{dormant,leafy,budding,bloom,fading,cut}.png` are individual transparent 16×16 RGBA sprites. The first five are grounded plant views. `cut` is a centered, non-rooted inventory illustration. The tall studies are individual 16×16 designs, not sliced double-block models.
- `species.tsv` identifies the 16 wildflowers, 12 shrubs, 8 tall flowers, 6 ground covers and 4 aquatic species and their real-world inspiration.

## Source and processing

One native Codex image generation per original, not an atlas. Each species starts with its own full-bloom master. Each of the five other generation requests attaches that original full-resolution PNG as its reference. A reference encourages visual continuity; it does not force pixel-identical geometry. `prompts/` preserves the individual art directions. The early multi-plant experiment is excluded from the sources, finished sprites and archives.

`originals/` holds the untouched image outputs. `processing-manifest.json` lists the native file identifier, source and texture SHA-256, prompt, reference, crop, nearest-neighbour sample, vertical alignment and connected-component count. The processing in `finish.py` keys the blue background and ranks nearby crop offsets for legibility and stem continuity. It never draws, recolors or repairs a plant. `review.py` only lays out the finished images and adds separate review captions. Automated checks are not visual sign-off or proof of gameplay integration.

The two final bundles separate the small review/texture package (`flora-16px.zip`) from the untouched reference files (`flora-originals.zip`). Combined, these include the processing code and metadata. The working job directory, rejected experiments, terminal controls and raw CLI logs are not part of either bundle.
