# Changelog

## 0.9.0-preview.6 — 2026-12-12

- Restore automatic offline preparation from the player's imported R&C1 PAL
  disc. Enable the mod and play. No separate Python or Pillow setup is needed.
- Reuse verified caches from previews 4 and 5. Rebuild missing stages on demand.
- Build a dedicated asset helper with an integrated audio renderer and a
  reduced CPython core. Replace Pillow at runtime with RGBA and PNG operations.
- Check the extracted Windows package and scan all native files in CI.

## 0.9.0-preview.5 — 2026-12-12

- Prepare both caches before playing with Python 3.12 and Pillow 13.0.0.
  Follow the [quick start](docs/QUICKSTART.md) after installing the Windows ZIP.
- Remove the packaged Python runtime, Pillow extensions and frozen launcher
  implicated in [OpenRAC #422](https://github.com/OpenRAC/openrac-mods/issues/422).
  Only the mod DLL and offline audio renderer remain as native binaries.
- Stop launching processes from the game. Keep verified legacy cache support,
  immutable retries and disc-local extraction. Scan the actual ZIP in CI.

## 0.9.0-preview.4 — 2026-12-03

### Fixed

- Restore round destination markers on the flight radar. The dial, health arc
  and markers use the same proportions, so contacts stay inside the glass in
  4:3, 16:9 and 16:10.

## 0.9.0-preview.3 — 2026-12-03

### Changed

- Ship the first-run preparer with the native runtime and audio baker as separate
  files inside the installable ZIP. Import the whole archive so the launcher
  keeps the extractor and its `_internal/` directory together.
- Clarify that the current playable preview uses the official development
  channel with public mod interface 1.42, Windows x64 and a PAL v2.00 disc.

## 0.9.0-preview.2 — 2026-12-03

### Changed

- Target the official public SDK 1.42 on Windows x64 / PAL Europe v2.00.
  The stock build uses the original ship travel/takeoff hooks and official
  camera, props and overlay APIs without a private bridge or replacement client.
- Play sound effects through official engine sound handles and Gemlik music
  through the native PAL music stream, retaining game and master volume settings.
- Prepare two private local caches: canonical resources in the per-mod data
  folder, then plugin-local GLB/WAV resources for official file-loading APIs.
  Both are checked before reuse; no extracted game assets enter the package.
- Update the IT/EN installation guide and stock SDK build instructions.
  The ship-provider interface remains available; travel API v1 is unchanged.

### Scope

- The stock PAL client completed Kerwan to Novalis with first-run preparation,
  the original galaxy map, the ship menu and a custom ship provider. The
  validation receipt identifies each tested build.
- NTSC-U canonical extraction remains separate from this PAL gameplay target.
  Original/Garage requires its own compatible provider and validated resources.
- The historical `space-voyages-v0.8.0` release remains unchanged.

## 0.9.0-preview.1 — 2026-12-03

### Added

- A bundled Windows asset preparer reads the player's own PAL v2.00 or NTSC-U
  disc data. It creates a private, atomic cache with all 18 destinations, three
  canonical ships, flight effects, asteroids, weapons and Gemlik audio.
- Complete cache checksum and format validation before reuse, with a fresh
  sibling cache after corruption. Original game data is opened read-only.
- A versioned C API for additional flight presentations, localized names,
  eligibility callbacks and exhaust hardpoints. A small authored C99 ship
  provider demonstrates the public interface without game resources.
- An English/Italian installation guide and independently buildable SDK tests.

### Changed

- Build against public SDK 1.42, using its service registry, game language and
  installed-data lookup when the runtime exposes them. Earlier compatible
  bridge clients retain size-checked fallbacks and the travel API v1.
- Use the production PAL native boarding confirmation, ship selection,
  remembered canonical preference, Select map/route, asteroid hit feedback and
  inherited game audio settings from the previously private 0.8.4 baseline.
- Keep scene/audio transport outside the public SDK table, in a versioned
  private bridge. The pinned source patch and reversible preparation tool are
  supplied; no modified game program is distributed.

### Scope

- Native gameplay in this preview is PAL. NTSC-U extraction and bindings have
  host coverage; the shipped manifest does not advertise NTSC gameplay.
- The Original/Garage ship needs its optional, separately validated provider
  resources. The automatic canonical pack does not invent a substitute model.
- SDK 1.42 alone cannot host this scene. A matching private bridge client is
  still required. Planetary flight and resident-station experiments are absent.
- The old 0.8.0 release and its historical source/validation remain available
  at the `space-voyages-v0.8.0` tag.
