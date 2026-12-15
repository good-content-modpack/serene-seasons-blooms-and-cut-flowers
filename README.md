# Better Seasonal Flora

Original artwork for Better Content. **Art only:** this repository does not contain a playable mod, a resource pack, or world-generation changes.

[![All 46 species in full bloom](art/seasonal-flora/review/00-bloom-index.png)](art/seasonal-flora/review/)

The [catalogue](art/seasonal-flora/species.tsv) includes 16 wildflowers, 12 flowering shrubs, 8 tall flowers, 6 ground covers and 4 aquatic plants. Each has five plant views (dormant, leafy, budding, flowering and fading) and a cut-flower illustration. The [review plates](art/seasonal-flora/review/) show all 276 sprites enlarged. The [Dawnstar pilot](art/dawnstar-pilot/) is a separate early study, not a 47th species.

## What's backed up

- [Transparent 16×16 sprites](art/seasonal-flora/textures/) and [untouched original PNGs](art/seasonal-flora/originals/), stored as individual files in Git.
- [Art prompts](art/seasonal-flora/prompts/), [processing manifest with SHA-256 hashes](art/seasonal-flora/processing-manifest.json), and [generation and processing notes](art/seasonal-flora/README.md).
- The original Python tools. Local job logs, rejected experiments and duplicate ZIP bundles are excluded.

## Restore

A normal checkout contains the finished artwork. No image-generation requests are needed. To check the original and processed files from the repository root on Linux:

```sh
cd art/seasonal-flora
python3 - <<'PY' | sha256sum --check --quiet
import json
from pathlib import Path
for asset in json.loads(Path('processing-manifest.json').read_text())['assets']:
    print(asset['sha256'], asset['original'], sep='  ')
    print(asset['texture_sha256'], asset['texture'], sep='  ')
PY
```

The batch scripts are the original working tools, not a restore step. `batch.py` can request new images if originals are missing. For offline reprocessing, `finish.py` expects the native filename in `.jobs/<species>/<stage>.source`; the manifest preserves it as `native_id`. The tools used Pillow 13.0.0 and the review plates use Liberation fonts.
