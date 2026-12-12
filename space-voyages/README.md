# Space Voyages

**Free spaceflight for Ratchet & Clank (2002), by noire342.**

Fly between 18 destinations with Gemlik's controls, original takeoff and landing,
asteroid fields, ship weapons and native game audio. Campaign coordinates still
determine where you can land; mandatory story trips retain native travel.

**0.9.0-preview.5 · Windows x64 · official public SDK 1.42 · PAL v2.00**

This preview uses the official client's ship hooks, camera, props, overlays and
sound system. Install it as a normal mod: **no replacement client or private
scene/audio bridge is required**. Before playing, prepare resources locally from your own disc
using Python 3.12 and Pillow 13.0.0. The package and repository contain no game assets.

[Download for Windows](https://github.com/noire342/openrac-mods/releases/tag/space-voyages-v0.9.0-preview.5) ·
[Guida rapida IT / Quick start EN](docs/QUICKSTART.md) ·
[Build and official SDK](docs/OFFICIAL_SDK.md) ·
[Local resource preparation](docs/ASSET_PREPARATION.md)

## Install

1. Use the official OpenRAC **development channel** on Windows x64 with public
   mod interface **1.42** and your own **PAL Europe v2.00** disc (`SCES_509.16` / SCES-50916).
2. Import the complete `space-voyages-0.9.0-preview.5-windows-x86_64.zip`
   through **Mods → Add a mod**. Close OpenRAC.
3. From the installed `plugins\space-voyages` folder, with Python 3.12 installed, run

   ```powershell
   py -3.12 -m pip install -r tools/requirements-assets-build.txt
   py -3.12 tools/prepare_local.py
   ```

   If your ISO is elsewhere, add `--data "C:\path\to\disc.iso"` to the second command.
   The script runs the included offline audio renderer. Wait for both PAL caches
   to pass verification. Nothing is downloaded by the script or the game.
4. Enable Space Voyages and Mods in the launcher. Leave **Scene assets folder**
   empty. Load a campaign, board an acquired ship and confirm departure.

The installed plugin folder must be writable during setup. The game reuses
verified resources without starting Python or another program. Repeat setup
if an update removes the caches. See the [IT/EN guide](docs/QUICKSTART.md)
for paths, controls and recovery.

## Fly, explore, land

| Control | Action |
| --- | --- |
| Left stick / D-pad | Steer; pull back to climb |
| Cross | Boost |
| Square / L1 | Lasers with Qwark's Shuttle or Blarg Fighter; Courier is unarmed |
| Triangle | Land when the unlocked-destination prompt appears |
| Select | Original galaxy map; set or clear a waypoint |
| Start | Ship/pause menu; Up/Down + Cross selects, Triangle/Start resumes |

Settings control direct pitch, asteroid fields, contacts, collision damage,
thruster flames and ship lasers. Music/Effects settings and the OpenRAC master
volume apply through the engine audio system. Italian/English text follows the
game language. Canonical ship preference uses the normal per-save lifecycle;
scene-local respawn grants no campaign rewards.

The local preparation supplies the three canonical ships. Original/Garage needs
its own compatible provider and validated resources; the extractor supplies no
live cockpit capture. Garage ownership and progress remain with that provider.

## Add ships or observe travel

The [ship-provider API](docs/SHIP_PROVIDERS.md) adds selectable authored
meshes/textures, localized names, engine hardpoints, eligibility gates and
selection events. Start with the [buildable C99 scout provider](examples/ship-provider).
Each presentation uses an owned canonical base for physics, weapons and native
landing. Custom landed actors and arbitrary native cutscene skeletons are
outside this interface.

The existing [travel C API v1](docs/API.md) remains unchanged. SDK 1.42 publishes
both tables through mod services; exported query fallbacks remain available.
See [SDK42.md](docs/SDK42.md) for capability guards and service lifetime.

## Compatibility and validation

| Target | Scope |
| --- | --- |
| Windows x64, official public interface 1.42, `rac1/pal` | Stock-client preview target; PAL Europe v2.00 only |
| NTSC-U v1.00, `SCUS_971.99` | Explicit canonical extraction profile; excluded from this preview's native gameplay manifest |
| PAL v1, Japanese revisions, other clients/platforms | Outside this release's validated target |

Native execution, GPU output, audible playback, saves and frame pacing require
checks in the actual game. Host suites, extraction and builds establish only
their respective checks. [Validation](docs/VALIDATION.md) and
[receipts](docs/validation) apply to their named builds and scenarios.

The public Space Voyages download is this preview. Planetary flight and
resident-station experiments are outside its scope.

## Build

From this directory with official SDK 1.42:

```powershell
cmake -S . -B build/space-voyages -A x64 -DOpenRACMod_DIR="<OpenRAC>/sdk/cmake" -DSPACE_VOYAGES_STOCK_CLIENT=ON
cmake --build build/space-voyages --config Release
ctest --test-dir build/space-voyages -C Release --output-on-failure
```

CMake writes `build/space-voyages/package/space_voyages`. The complete Windows
archive also needs the [offline tool packaging step](docs/OFFICIAL_SDK.md#build-the-complete-windows-package).
Do not add locally generated resource caches to the source or release archive.

Source: GPL-3.0-or-later. Public API headers and the scout example carry MIT notices.
