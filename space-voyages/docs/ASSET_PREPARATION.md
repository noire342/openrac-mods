# Local game asset preparation

**0.9.0-preview.6 · official SDK 1.42 stock client · Windows x64 / PAL v2.00**

The public Space Voyages package contains **zero Ratchet & Clank assets**.
It ships executable/source tools and their licenses. Models, textures, fonts,
effects, and PCM audio are derived on the player's computer from their own disc.
The preparer never downloads resources, launches the game, opens an audio
device, changes the source ISO/exports, or requires a private RAM capture.

## Two local caches

Install the complete Windows ZIP, enable the mod and play. See the
[quick start](QUICKSTART.md). Leave `assets_directory` empty. The mod starts
`tools/windows-x86_64/space-voyages-assets.exe` directly when a cache is needed.
It runs the packaged source with a dedicated CPython 3.12.16 build.
The native OpenRAC audio renderer is linked into the same process. PNG and atlas
operations use the included readers and zlib. No separate Python or Pillow
installation, network connection or extra command is needed.

| Cache | Default location | Purpose |
| --- | --- | --- |
| Canonical | `<mod-data>/scene-assets/native-assets-v1-pal` | Verified scene data |
| SDK | `<plugin>/assets/native-sdk42-v1-pal` | GLB models, images and WAV effects |

The mod also checks the plugin-local canonical cache from preview.5. A
verified cache is reused without starting the extractor. The SDK cache must
stay in the plugin directory. Keep all generated data private.

OpenRAC provides its game data path. The reader looks for the player's ISO,
including `iso_data/rac1/disc.iso`, and checks the boot executable size and
SHA-1 for PAL Europe v2.00 (`SCES_509.16`). A failed or interrupted build
can be retried at the next launch. Existing corrupt outputs are kept and a free
`-retry-N` sibling is used. If all 16 slots are occupied, move obsolete caches
elsewhere first.

## Developer verification

These optional commands exercise the packaged helper from the installed folder.
Use new output directories for manual conversion.

```powershell
$helper = "./tools/windows-x86_64/space-voyages-assets.exe"
& $helper --self-test
& $helper --data "D:/Discs/disc.iso" --region pal --out local-assets/pal
& $helper --verify local-assets/pal --region pal
& $helper --native-from local-assets/pal --region pal --out local-assets/sdk
& $helper --verify-native local-assets/sdk
```

`--native-from` converts a verified canonical pack into GLB groups and 16-bit
WAV effects, preserving intro and loop slices. PAL music uses native disc
sector metadata. The converter checks that its source remains unchanged.

The output contains `native-assets.tsv`, `native-assets.json`,
`native-inventory.sha256` and `native-ready.txt`. The marker is
`SVSDK42ASSET1\npal\n`; the inventory and manifest describe the files and
verified source. `--verify-native` checks the completed representation without
requiring the original temporary directory. Runtime checks the regional marker
and inventory before reuse. These are local files, never package contents.

The source invocation is `python tools/prepare_assets.py --native-from ...`
with the same options and build dependencies. NTSC-U canonical extraction
does not enable the PAL-only stock gameplay manifest or certify NTSC audio.

## First preparation

Allow several minutes and roughly 2 GiB of temporary free disk space. The helper
writes progress to `prepare-pal.log` and `prepare-native.log` under
`<mod-data>/scene-assets`. The first complete PAL preparation measured 373.453 seconds on the author's
computer for the canonical pipeline; it is not a timing guarantee for the
two-stage stock setup. Subsequent loads use the complete caches. Temporary files are created
beside the requested output and cleaned up after success or a reported failure.

The pipeline uses the established OpenRAC editor's readers and native audio
code. Its versioned source subset is in `tools/vendor/openrac`; `UPSTREAM.json`
records every file's size and SHA-256. It is pinned to the format-4 editor and
matching SoundPlayer/SPU API used by this asset pipeline, independently of the
runtime SDK. The newest OpenRAC extractor has evolved its export and audio APIs;
an unrelated installed editor is not imported implicitly.

Only required levels are exported: Blarg 6, Gemlik 13, Drek's fleet 17, and the
native flight scene 98. All station terrain and placed TIE LOD0 geometry is
retained, with original lighting, texture wrapping, and lossless padded atlases.
Only required Moby classes are exported: cinematic ships 531/532/533, native
asteroids 212/1412, and the Gemlik laser 1009. Native globe previews, font metrics,
radar, flames, health, reticle, and Gemlik audio are read directly from the disc.

The resulting canonical pack has:

- 15 planetary globes and three distinct station/fleet assemblies: 18 destinations.
- Three canonical ships, two native asteroid variants, native weapon/effect data.
- 13 semantic audio roles rendered locally by the matching OpenRAC SPU/ADSR code,
  original Gemlik requested music tracks 2/3, neutral gain/pitch, native loop points,
  and the reviewed destruction-distance profile.
- No dependency on the optional Original/Garage hull, cockpit, Ratchet/Clank crew,
  or any private RAM/pose capture.

Optional `--levels "C:\path\to\port\pal"` reuses existing **unmodified format-4**
OpenRAC exports. Levels 6, 13, 17 and 98 must match the verified region. If an
installed export uses another format, omit this option: the bundled reader
creates its own temporary exports. Model/texture/topology consistency is checked
by each builder before it extends the pack. No graphics-pack override is used.

## Cache contract

Pipeline version 1 publishes into a cache such as `native-assets-v1-pal`.
All stages operate in a fresh sibling directory. After every stage's source and
output checks and a final self-contained verification, the helper writes:

- `asset-manifest.json`: schema 1, pipeline_version 1, status `complete`, verified
  region and boot identity, canonical catalog, source-code/helper hashes, stage
  results, source-unchanged result, elapsed time, and full relative-file SHA-256
  inventory. No path outside the cache is required by the cache verifier.
- `cache-ready.txt`: exact bytes `SVASSET1\npal\n` or `SVASSET1\nntsc\n`.
- `cache-inventory.sha256`: deterministic sorted standard `sha256sum` records,
  `<64 lowercase hexadecimal characters>  <relative path>\n`, covering all
  runtime files and provenance metadata. Only these three top-level control
  files are excluded to avoid self-reference. The DLL verifies every listed
  file before reusing a cache.

The complete staging directory is then renamed to the new output on the same
volume. Existing outputs are refused; incomplete directories are never reused.
The historical provenance JSON files retain their original source/stage paths as
audit information. Use `--verify` above to check a published cache; the older
individual builder verifiers additionally compare their temporary parents while
the pipeline is running.

Do not upload the generated cache, level exports, source audio staging files,
or any private assets with a public release. The mod publisher should package
only the mod and offline extractor, corresponding source and notices.

## Build from source

See the [Windows build recipe](OFFICIAL_SDK.md#build-the-complete-windows-package).

A source-only invocation is also supported after building `tools/audio_bake`:

```powershell
python tools/prepare_assets.py --data "C:\Discs\owned.iso" --region pal --out local-assets/new-cache `
  --audio-baker build/audio/Release/space_native_audio_bake.exe
python -m unittest discover -s tools -p test_prepare_assets.py -v
```

The mod source and vendored readers are the corresponding source for the offline
tools. `tools/vendor_openrac.py` can reproduce its source subset from the
documented compatible OpenRAC snapshot into a new directory. Refreshing to a new
reader/audio API requires fresh full-disc validation for each supported region.
The vendor preserves the MIT editor license, GPL-3.0-or-later notices for shared
tools/audio code, and upstream third-party notices. These licenses cover the
tools and never grant redistribution rights to the game resources.
