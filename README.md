# Serene Seasons: Blooms & Cut Flowers

Forge 1.20.1 mod for Good Content, using Serene Seasons. Plants generate in Overworld patches; aquatic plants float on source water. Right-click a flowering plant with an empty main hand to take a cut flower. Cut flowers cannot be planted. Break and replant the whole plant to move it. A harvested specimen carries its harvest year with it, including while stored. Stage changes use random ticks; picking checks the current calendar on the server.

## Building and adding a species

Use Java 17, Python 3 and `./gradlew verifyFull stageRuntimeJar`. Add a unique slug and growth form to `art/seasonal-flora/species.tsv`, six sprites in `art/seasonal-flora/textures/<slug>/` and a matching row in `flora.tsv`. The bloom window is half-open, in northern sub-seasons from spring 0 to winter 9; rarity is the denominator of the per-chunk patch probability. Growth forms share one-block art, including tall flowers. Rebuild before starting a fresh world. No Java registration edits are needed.

`./gradlew reobfFixtureJar` builds a **test-only** secondary mod under `build/reobfFixtureJar/output.jar`. Never distribute it. For an isolated dedicated-server fixture with the runtime mod and dependencies, start with `-Dflora.disposableFixture=first`, wait for `FLORA_FIXTURE_OK first`, stop cleanly, then reopen only that fixture with `-Dflora.disposableFixture=restart` and check `FLORA_FIXTURE_OK restart`. This changes the fixture's calendar and places blocks above spawn.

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
