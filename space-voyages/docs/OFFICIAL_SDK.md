# Official SDK: stock-client build

Space Voyages **0.9.0-preview.6** targets the official OpenRAC public mod
interface **1.42**, Windows x64 and **PAL Europe v2.00** (`SCES_509.16`).
It is a normal mod using the stock client's public presentation APIs and named
ship hooks. No private scene/audio transport, source patch or replacement
OpenRAC executable is required for this build.

The stock backend is distinct from historical bridge builds. Their native
receipts and API 1.20 minimum do not certify the 1.42 backend. The current release is recorded in
[VALIDATION.md](VALIDATION.md), scoped to exact artifacts and scenarios.

## Runtime integration

The two travel hooks are `rac1.ship.travel_to` and
`rac1.ship.init_transition`. They retain the original departure and landing
sequences and the selected canonical carrier. The autosave hook
`rac1.save.request_autosave` keeps canonical ship preference in the normal
per-save mod-data lifecycle. Mandatory story travel remains native.

Space presentation uses official camera, visibility, prop and overlay APIs.
Automatic first launch prepares plugin-local GLB models and WAV effects from a verified local
canonical cache. The engine owns rendering and sound playback. Original Gemlik
music uses the native PAL streaming path; sound effects use public sound
handles. Game Music/Effects settings and OpenRAC master volume remain applicable.
No external audio device or separate scene renderer is installed.

The DLL checks capabilities and required bindings. Building against SDK 1.42
does not substitute for checking the running client's public interface and the
PAL game revision. NTSC-U has a canonical extraction profile, but this preview
advertises only PAL native gameplay.

## Public services and persistence

[SDK42.md](SDK42.md) describes the size/minor/function-pointer guards and
service lifetime. SDK 1.42 publishes `space-voyages/travel` and
`space-voyages/ships`; consumers discover them after mods finish loading.
Separate exported queries remain available. The [travel API v1](API.md) is
unchanged; the [ship-provider API](SHIP_PROVIDERS.md) is a separate table.

Canonical preference remains a versioned 12-byte payload in the normal `.moddata`
sidecar. It records canonical identity and observed ownership, not a space
position or pointers. Unknown/malformed future data is left unwritten.
New story acquisitions restore the physically boarded ship as the default;
an optional garage provider owns its own selection. Authored ship visuals do
not grant a canonical base or install a custom landed actor.

## Build the mod

Use the official SDK CMake package identified by [sdk.lock](../sdk.lock).
From the `space-voyages` directory with an x64 Visual Studio C++ toolchain:

```powershell
cmake -S . -B build/space-voyages -A x64 -DOpenRACMod_DIR="<OpenRAC>/sdk/cmake" -DSPACE_VOYAGES_STOCK_CLIENT=ON
cmake --build build/space-voyages --config Release
ctest --test-dir build/space-voyages -C Release --output-on-failure
```

SDK 1.42 selects the stock backend by default; the explicit option makes the
intended build clear. CMake generates an API 1.42 manifest with the named ship
hooks. The output is `build/space-voyages/package/space_voyages`.
A mod-only build does not create the offline extractor.

## Build the complete Windows package

Developers need Python 3.12, CMake, x64 MSVC and a fresh checkout of
[CPython 3.12.16](https://github.com/python/cpython/tree/2c2462afc5d978d31f3d073001fc202d269917ff)
and [zlib 1.3.2](https://github.com/madler/zlib/tree/da607da739fa6047df13e66a2af6b8bec7c2a498).
Use disposable checkouts. `build_runtime.py` verifies both commits and edits
the CPython sources in place before compiling. From a Visual Studio developer
PowerShell opened in the mod source directory, run

```powershell
python -m pip install -r tools/requirements-assets-build.txt
python tools/build_runtime.py --python "<cpython checkout>" --zlib "<zlib checkout>" --out build/runtime --msbuild (Get-Command MSBuild.exe).Source
python tools/package_release.py --build-package build/space-voyages/package/space_voyages --runtime build/runtime --out dist/space-voyages
python tools/check_catalog.py --catalog "<OpenRAC/openrac-mods checkout>" --dist dist/space-voyages
```

The output directory must be new. It receives the Windows ZIP, corresponding
source ZIP, release audit and SHA-256 checksums. Keep game files, prepared
caches and private captures out of the release.

The mod DLL uses `CreateProcessW` for its fixed local helper. The helper links
the audio codec and uses an isolated CPython core with a fixed entry point and
an explicit list of source modules. There is no Python CLI. This build omits
winreg, _winapi, msvcrt, sockets (including signal wakeups), ctypes and Pillow. It removes process control,
shell launch and permission changes from the OS module. It runs with the user's
permissions. See `tools/build_runtime.py` and `tools/audio_bake/asset_host.cpp`
for the build profile and startup code.

See the [IT/EN quick start](QUICKSTART.md) and [cache guide](ASSET_PREPARATION.md)
for automatic first launch, retries and verification.

## Verification and rollback

Host suites exercise capability guards, services, travel state/control paths,
prop/overlay submissions, native-audio calls, provider bounds and asset/cache
orchestration. They do not prove actual GPU output, audible playback, campaign
travel, saves or frame pacing. Those require native checks against the exact
packaged DLL and official client. See [validation](VALIDATION.md) for what has been tested.

Historical [22 November evidence](validation/official-sdk-2026-11-22.json)
concerns the older bridge-based 0.8.4 artifacts, including its private local
resource bundle. It is not a stock-client receipt or content of this package.
Do not combine older results into a complete-campaign or cross-region claim.

For rollback, close the game and disable/remove this mod through the launcher,
or restore the previous matching mod and configuration. The official client
requires no patch reversal. Keep any older bridge build with its own matching
profile and instructions; do not mix the DLLs or API assumptions.
