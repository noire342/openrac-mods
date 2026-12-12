# Official SDK 1.42 integration

The **0.9.0-preview.6 stock-client build requires public API 1.42**.
It uses official ship hooks, camera, props, overlays and sound playback.
There is no private bridge requirement. Historical API 1.20/1.31 builds and
private SDK 1.17 builds are separate targets with different runtime contracts.

## Runtime capabilities

The stock manifest declares `rac1.ship.travel_to` and
`rac1.ship.init_transition` for native departure/landing integration, plus
`rac1.save.request_autosave` for normal preference persistence. Public
presentation capabilities are checked before use. The PAL resident bindings
are specific to PAL Europe v2.00; an available public SDK does not make an
unsupported disc revision compatible.

The shared optional-service facade checks public major/minor, reported table
size and the function pointer before every optional API read. Short tables are
copied into a zero-initialized local facade. Older-host tests remain useful for
these guard paths; they do not lower the stock mod's API 1.42 requirement.

| Interface | Public capability | Guard/failure behavior |
| --- | --- | --- |
| `language(native_fallback)` | 1.35 `game_language` | Existing disc-language fallback |
| `game_data_dir(game, out, capacity)` | 1.33 `game_data_dir` | Empty output and the SDK error code |
| `mod_services_supported()` | 1.42 service callbacks and lookup | `false` |
| `on_mods_loaded(fn, user)` | 1.42, during mod load | SDK error code |
| `provide_service(name, version, static_table, table_size)` | 1.42, during mod load | SDK error code |
| `find_service(name, min_version, min_table_size)` | 1.42 | Empty `ModService` |

Official `it` selects Italian text; `en`, `fr`, `de`, `es` and `ja` use the
existing English mod text. Missing/malformed results use the native fallback.
The mod does not override the game's language.

## Local data paths

Game paths are UTF-8 and read-only. The manifest declares `reads_games: ["rac1"]`.
The caller supplies the path buffer. Positive results are accepted only when
the reported path fits and its first zero terminator is at that length.
Failures clear the first output byte, preventing reuse of a partial path.
The host distinguishes missing game data (`0`), unavailable/short buffers
(`OPENRAC_HOOK_UNKNOWN`) and undeclared cross-game reads (`OPENRAC_HOOK_REFUSED`).

The stock backend keeps canonical data in the host's per-mod directory and
converts it into GLB/WAV resources under the installed plugin. Public prop and
sound file APIs use plugin-relative paths; a canonical cache alone is not the
stock runtime representation. Both caches are local-only. See
[ASSET_PREPARATION.md](ASSET_PREPARATION.md) for their contracts.

## Service lifetime and load ordering

Register provider tables and the `on_mods_loaded` callback inside
`openrac_mod_load`. Names start with the mod id and a slash:
`space-voyages/travel` and `space-voyages/ships`. Tables are plain C structs with
`uint32_t size` first. Use immutable static storage: OpenRAC borrows pointers
rather than copying tables. Callback functions and `user` context remain valid
until unload. A temporary `SdkServices` facade owns none of that storage.

Discover services in `on_mods_loaded` or later so providers loaded after the
consumer are visible. The callback runs once before the first game tick;
registration from it is already too late. Registration preserves duplicate-name
and too-late error codes.

`find_service` returns borrowed `table`, `provider`, `version` and `table_size`
metadata. It rejects failed lookup, an older version, absent provider id, short
descriptor, null table, short registered table and inconsistent size prefix.
The validated prefix is bounded by the registered allocation. Supply the entire
required prefix size before casting or reading provider-specific members.
Provider documentation defines callback thread, ownership and behavior.

The [travel API v1](API.md) is unchanged. The separate
[ship-provider interface](SHIP_PROVIDERS.md) adds authored flight presentations
without changing canonical ownership or native landed actors. Exported queries
remain available alongside SDK service discovery.

## Validation scope

The adapter suite covers language fallback, UTF-8 paths, malformed/partial
output, static table/callback lifetime, discovery after load, duplicate/late
registration, malformed service metadata, labels, saves and hook chaining.
Guard-page and older-minor tests check safe facade access, not game compatibility.
Stock travel, prop/overlay rendering and engine audio have their own host tests.

A successful host suite does not establish native takeoff, freeflight, landing,
saves, visible output, audible playback or performance. Consult
[VALIDATION.md](VALIDATION.md) and the [build-specific receipts](validation)
for completed native scenarios before publishing or claiming runtime proof.
