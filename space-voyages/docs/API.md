# Public APIs — 0.9.0-preview.6

Space Voyages exposes two separate MIT-licensed C interfaces. The existing
travel v1 layout, phase values and exported query remain unchanged.
Ship providers use a new table and cannot cast or extend the travel table.
Both APIs are called on the game's thread.

| Contract | Header | SDK 1.42 service | Export fallback |
| --- | --- | --- | --- |
| Observe travel, v1 | [space_voyages_api.h](../include/space_voyages_api.h) | `space-voyages/travel` | `openrac_space_voyages_query(1)` |
| Add flight presentations, v1 | [space_voyages_ships.h](../include/space_voyages_ships.h) | `space-voyages/ships` | `openrac_space_voyages_ships_query(1)` |

## Discovery and lifetime

On public SDK 1.42, reserve `on_mods_loaded` during `openrac_mod_load`, then
use `service_find` in that later callback or after it. Request the named
service with minimum version 1. Before casting, check the returned version,
registered `table_size`, non-null table and the table's own `size`/`version`.
The host keeps service tables available until program shutdown.

Older compatible clients can resolve the exported query from the **already
loaded** Space Voyages library. Declare `load.after: ["space-voyages"]` for
such a consumer and discover it after your own load succeeds. Do not load a
second DLL instance. Null means the Session or requested version is unavailable.
Check the table prefix before reading its fields. The
[working C99 provider](../examples/ship-provider/provider.c) demonstrates both
paths, including runtime guards before accessing SDK 1.42 tail fields.

Provider callbacks and their `user` storage remain the consumer's
responsibility. The loader does not invoke unload after a failed mod load:
do not register pointers that might be freed by a later load failure.
Register ships after successful loading; unsubscribe/remove successfully
before any hot unload. SDK 1.42 performs normal mod unload at process shutdown.

The stock preview requires official public interface 1.42 and PAL Europe
v2.00, as described in [OFFICIAL_SDK.md](OFFICIAL_SDK.md). Both interfaces use
the normal stock-client mod; neither requires a private scene/audio bridge.
Older-host export fallbacks describe consumer compatibility and historical
builds, not permission to load the stock mod on an API older than 1.42.

## Travel state and events — unchanged v1

```cpp
space_voyages_state_v1 state{};
state.size = sizeof(state);
if (travel->get_state(&state)) {
    // Snapshot only: copy/use state.phase, state.origin, state.position, etc.
}
```

`get_state` returns `1` on success, otherwise `0` for an unavailable Session,
null output or undersized output struct. State contains no borrowed game
pointers and grants no progress, coordinates or travel authority.

| Field | Meaning |
| --- | --- |
| `phase` | 0 Ground, 1 Departure, 2 FreeFlight, 3 Approach, 4 Arrival |
| `origin`, `destination`, `candidate` | Native level IDs, or -1 when absent |
| `candidate_unlocked` | Candidate is currently eligible for selection; proximity alone does not permit landing |
| `paused` | Flight pause/map state |
| `position[3]`, `speed` | Galaxy coordinates (+X forward, +Z up), game world units and units/second |

Departure includes native takeoff and the animated space entry. Completed
arrival returns to Ground. Scene-local respawn reuses Departure → FreeFlight
without a new campaign visit; destruction itself retains FreeFlight and
clears the candidate. A phase value is not proof that a native loader,
physical input or GPU draw succeeded.

There are at most 16 subscriptions:

```cpp
static void changed(void* user, const space_voyages_state_v1* state) {
    // The state pointer is borrowed for this callback only; copy if needed.
    (void)user;
    (void)state;
}

uint32_t token = 0;
if (travel->subscribe(changed, user, &token)) {
    // Keep token and the callback/user storage alive.
}
// Before releasing callback/user storage:
travel->unsubscribe(token);
```

`subscribe`/`unsubscribe` return `1` on success and `0` otherwise. Notifications
report travel transitions; they are not position updates every frame.
A listener may unsubscribe during a callback. Newly added listeners receive
later events; explicitly read the current state when initially attaching.
Callbacks must finish quickly and must not change level, reenter the travel
handoff or unload mods. Ordinary world-frame callbacks are suspended during
the exclusive flight scene, while these transition notifications continue.

The native ID 18 cannot distinguish optional Veldin Home from final campaign
Veldin: both use program 18. Never infer Home from that ID, the visible ship,
a menu label or tutorial 0. Logical route resolution and loading belong to
the separate destination bridge/provider; travel v1 exposes no world-mount,
teleport, ticket or progress-write operation. See
[CUSTOM_DESTINATIONS.md](CUSTOM_DESTINATIONS.md) and
[VELDIN_GARAGE.md](VELDIN_GARAGE.md) for those separate contracts.

## Ship providers — new v1

The new table offers `register_ship`, `unregister_ship`, `select_ship` and
`get_selection`. A registered definition supplies:

- A unique namespaced ID and English/Italian display names.
- Authored triangle meshes and RGBA8 textures, copied into bounded storage.
- Engine hardpoints/tint, with optional availability, selection-veto and event hooks.
- A validated canonical base identity: Original (0), Green (1), Red (2) or Purple (3).

A successful registration returns an opaque ownership token. Definitions,
strings, mesh buffers, pixels and mounts are deeply copied; callback code
and `user` remain borrowed. Duplicate IDs preserve the first registration.
Registration/removal returns `BUSY` during a scene, native menu, boarding or
live graphics ownership, including reentrant callback attempts. Retry when
grounded; do not unload callback code after a failed removal.

The normal ship menus and API requests share ownership/gating rules. Only a
living freeflight can select a custom token; token `0` restores the current
canonical base model. The registry admits at most 8 custom presentations,
8 mesh parts per ship, 16 mounts per ship, 8 MiB copied data per ship and
32 MiB in total. See [SHIP_PROVIDERS.md](SHIP_PROVIDERS.md) for complete data
validation, return codes, callbacks and lifetime rules.

The custom hull and hardpoints actually render in the flight scene. The base
keeps its existing physics, weapons, audio profile and native landing carrier.
A provider cannot unlock an unowned base or claim arbitrary native cutscene
skeleton support. A separate world/garage integration owns any custom landed
appearance. Custom selection lasts for the voyage; a provider wanting save
persistence stores its stable ID in its own save data, never the runtime token.
The existing canonical ship preference payload is unchanged.

Build and install [examples/ship-provider](../examples/ship-provider) to try
**Authored Scout / Esploratore** on an owned Green base. Its code independently
authors the geometry/texture and includes both service discovery paths; it
does not ship extracted game assets.

## Separate Garage contracts

The optional Garage provider keeps its own fleet and canonical campaign
interfaces. They are not revisions of either Space Voyages table:

| Contract | Header | Purpose |
| --- | --- | --- |
| Garage fleet v1 | [openrac_veldin_garage_v1.h](../include/openrac_veldin_garage_v1.h) | Ownership, selected ship and world actors |
| Canonical campaign v1 | [openrac_veldin_campaign_v1.h](../include/openrac_veldin_campaign_v1.h) | Validated PAL coordinates and visits |
| Canonical campaign v2 | [openrac_veldin_campaign_v2.h](../include/openrac_veldin_campaign_v2.h) | Explicit live/persisted provenance and profile revision |

These provider headers retain their own GPL-3.0-or-later notices. Space Voyages
prefers campaign v2 when present; invalid/unready v2 is not bypassed by querying
v1. Home requires a compatible, ready provider, matching current generation,
validated canonical campaign snapshot and valid destination lookup. It never
substitutes Home's template RAM for campaign progress or grants coordinate 18.
The retail-disc first-run extractor supplies no Garage/Original RAM capture.
