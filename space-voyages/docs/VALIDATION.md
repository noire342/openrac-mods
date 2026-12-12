# Validation — Space Voyages on the official client

## Preview.6 automatic preparation

The release check runs the actual packaged helper with the Python environment
overridden and only the Windows system folder on PATH. It loads the disc readers
and export modules, checks PNG and synthetic ADPCM, rejects missing game data,
verifies a synthetic scene, builds the SDK cache and verifies the result.
Host tests cover automatic launch, older caches, invalid data and retry slots.
The [catalog scanner](https://github.com/OpenRAC/openrac-mods/tree/1c4fb544fd5174111ce59366e88ee8460ce6c515/tools)
checks the complete ZIP including both DLLs and the helper executable.
A full PAL extraction and an in-game flight on this exact build remain unverified.

## Preview.5 offline setup

The Windows host run with SDK 1.42 passed 45 C++ tests and 105 Python tests
with six optional skips. The SDK checker accepted both manifests. The new
setup tests use synthetic fixtures for missing discs, local discovery,
interrupted conversion, retry slots and reuse. CI scans the exact MSVC
archive with [OpenRAC's scanner](https://github.com/OpenRAC/openrac-mods/tree/1c4fb544fd5174111ce59366e88ee8460ce6c515/tools).
There is no full-disc or in-game receipt for preview.5. Earlier flight results
below apply only to their original builds.

## Earlier stock previews

The Windows preview ran on the official OpenRAC PAL development client with
interface 1.42. The [stock-client receipt](validation/stock-sdk42.json) records
the exact preview.2 client, helper and mod hashes. All sessions used isolated
settings and synthetic progress without a memory card. Preview.3 ships the
extractor's native dependencies as individual files. Its download carries its
own audit and checksums.

## Preview.4 radar

The public overlay regression test verifies the round sprite mask and the
position of every contact against the radar glass in 4:3, 16:9 and 16:10.
The runtime uses the official client overlay and the existing local resource
caches. Neither the asset preparer nor the cache format changed in this update.

## Native PAL runs

| Scenario | Observed result |
| --- | --- |
| First launch from two empty caches | The bundled helper read owned PAL data and generated both caches. The original departure, free flight, native mixer and landing completed from Kerwan to Novalis. |
| Final DLL with prepared resources | Select opened the original galaxy map. Start opened the native ship menu. The authored scout was selected and visibly rendered with both engine hardpoints. The trip landed on Novalis with the canonical Green carrier and restored campaign control. |
| Earlier stock renderer experiment | The original world stopped for 360 probe ticks and resumed after releasing the native camera and HUD controls. |

Both travel runs used Vulkan and exited normally. The first launch preceded the
controller report fix. Its extraction path and bundled helper are identical to
the final release. The receipt records the two DLL hashes separately.

## Build and contract tests

- 47 C++ tests passed, including checks with local PAL and NTSC packs. The three
  affected stock backend suites passed again after the input and air changes.
- 100 Python tests passed with the native audio codec fixture enabled. Six legacy
  or optional capture tests were skipped.
- The unmodified official SDK manifest checker accepted the three public hooks.
- The C99 ship provider compiled with warnings treated as errors.

## Scope

The shipped manifest enables Windows PAL v2.00 gameplay. NTSC-U has extraction
and host coverage. The native runs cover the specific scenarios above on
Vulkan. Per-save restoration, all ship and campaign variants, every renderer,
physical audio and frame pacing are separate checks. Mixer stream initialization
was observed. These runs did not use the player's settings or saves.

The [0.9 preview.1 receipt](validation/sdk42-2026-12-03.json) and
[November SDK migration receipt](validation/official-sdk-2026-11-22.json)
record the historical bridge-client builds. Earlier 0.8.0 validation remains at
its [original tag](https://github.com/noire342/openrac-mods/tree/space-voyages-v0.8.0/space-voyages).
