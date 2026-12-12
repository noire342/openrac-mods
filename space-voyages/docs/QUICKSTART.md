# Guida rapida / Quick start

**Space Voyages 0.9.0-preview.6 · Windows x64 · official public SDK 1.42**

[Italiano](#italiano) · [English](#english) · [Comandi / Controls](#comandi--controls)

[Download the complete Windows ZIP](https://github.com/noire342/openrac-mods/releases/tag/space-voyages-v0.9.0-preview.6).
The earlier Kerwan to Novalis flight was on a previous build.
See the [validation record](VALIDATION.md) for the exact tested builds.

## Italiano

### Prima di iniziare

Usa il **canale di sviluppo ufficiale** di OpenRAC per Windows x64 con
**interfaccia mod pubblica 1.42** e il tuo disco **PAL Europa v2.00** (`SCES_509.16`, SCES-50916), importato con
la normale preparazione del gioco. Non servono bridge, patch al client o un
eseguibile OpenRAC modificato. La mod non include il gioco né le sue risorse.

La cartella della mod installata e la sua cartella dati devono essere scrivibili.
Mantieni disponibile l'ISO importata: il solo eseguibile estratto non basta.
Conserva i tuoi salvataggi prima di provare una preview.

### Installazione e primo volo

1. In **Mods → Add a mod** importa il pacchetto completo
   `space-voyages-0.9.0-preview.6-windows-x86_64.zip`. Attiva Space Voyages e
   l'interruttore Mods del gioco. Non copiare soltanto la DLL.
2. Lascia vuota **Scene assets folder / Cartella risorse** (`assets_directory`).
   Avvia il gioco normalmente dallo stesso profilo OpenRAC.
3. Attendi la preparazione locale iniziale: può richiedere diversi minuti.
   L'estrattore incluso non richiede Python o un editor separato.
4. Carica una campagna e sali su una nave già ottenuta. Croce conferma la
   partenza; Triangolo fa scendere. Dopo un decollo idoneo inizia il volo libero;
   le partenze narrative obbligatorie mantengono il viaggio originale.
5. Avvicinati a una meta sbloccata e premi Triangolo quando compare il prompt
   di atterraggio. Le coordinate della campagna restano necessarie.

### Risorse locali e problemi comuni

L'estrattore legge il disco senza modificarlo e crea **due cache**: i dati
canonici nella cartella dati della mod e i modelli/audio per le API ufficiali
nella cartella della mod installata. Entrambe restano sul tuo PC e vengono
riutilizzate. La [struttura condivisa](#cartelle--folders) mostra percorsi e log;
[ASSET_PREPARATION.md](ASSET_PREPARATION.md) spiega i dettagli.

| Problema | Cosa controllare |
| --- | --- |
| Mod rifiutata dal launcher | Interfaccia pubblica 1.42, Windows x64 e profilo PAL v2.00 |
| Estrattore mancante | Reinstalla tutto il pacchetto, mantenendo la struttura delle cartelle |
| Preparazione del disco fallita | Leggi `prepare-pal.log`; verifica ISO e cartella dati del profilo |
| Preparazione delle risorse native fallita | Leggi `prepare-native.log`; verifica spazio libero e scrittura nella mod installata |
| Vecchia cartella risorse configurata | Svuota `assets_directory` per tornare alla preparazione automatica |
| Cache danneggiata | La mod prova una nuova cartella `-retry-N`; controlla i log se gli slot disponibili sono esauriti |

Non rinominare un disco di un'altra revisione per farlo sembrare compatibile.
NTSC-U dispone di un profilo di estrazione, ma non è abilitato per il volo in
questa preview PAL. PAL v1 e versioni giapponesi non sono supportate.

## English

### Before starting

Use the official OpenRAC **development channel** for Windows x64 with
**public mod interface 1.42** and your own **PAL Europe v2.00** disc (`SCES_509.16`, SCES-50916), imported through
the normal game setup. No bridge, client patch or replacement OpenRAC executable
is needed. The mod includes neither the game nor its resources.

The installed mod folder and its mod data folder must be writable. Keep the
imported ISO available: an extracted boot executable alone is insufficient.
Keep a copy of your saves before trying a preview.

### Install and take off

1. Import the complete `space-voyages-0.9.0-preview.6-windows-x86_64.zip`
   through **Mods → Add a mod**. Enable Space Voyages and the game's Mods switch.
   Keep the whole package rather than copying only its DLL.
2. Leave **Scene assets folder / Cartella risorse** (`assets_directory`) empty.
   Start the game normally from the same OpenRAC profile.
3. Allow several minutes for first-run local preparation. The bundled extractor
   requires no Python installation or separate editor.
4. Load a campaign and board an acquired ship. Cross confirms departure;
   Triangle disembarks. Eligible trips enter freeflight after the original
   takeoff; mandatory story trips retain native travel.
5. Approach an unlocked destination and press Triangle when its landing prompt
   appears. Campaign coordinates remain required.

### Local resources and troubleshooting

The extractor reads your disc without changing it and creates **two caches**:
canonical resources in the mod data directory, then models/audio for official
APIs under the installed mod folder. Both stay on your PC and are reused.
The [folder layout](#cartelle--folders) identifies the caches and logs;
[ASSET_PREPARATION.md](ASSET_PREPARATION.md) explains preparation and verification.

| Problem | Check |
| --- | --- |
| Launcher rejects the mod | Public interface 1.42, Windows x64 and a PAL v2.00 profile |
| Extractor missing | Reinstall the complete archive with its folder layout intact |
| Disc preparation failed | Read `prepare-pal.log`; check the profile's ISO and game data directory |
| Native resource preparation failed | Read `prepare-native.log`; check free space and write access to the installed mod folder |
| Old configured resource path | Clear `assets_directory` to restore automatic preparation |
| Damaged cache | The mod tries a fresh `-retry-N` sibling; read the logs if all retry slots are occupied |

Do not rename a different disc revision to make it appear compatible. NTSC-U
has an extraction profile, but its gameplay is not enabled by this PAL preview.
PAL v1 and Japanese revisions are unsupported.

## Cartelle / Folders

Install the complete package in the selected game's plugin directory.
Installa il pacchetto completo nella cartella plugin del gioco selezionato:

```text
<game-data>/plugins/space-voyages/
  openrac-mod.json
  lib/windows-x86_64/space_voyages.dll
  tools/windows-x86_64/space-voyages-assets.exe
  tools/windows-x86_64/python312.dll
  tools/windows-x86_64/Lib/...
  tools/windows-x86_64/LICENSE-python.txt
  tools/windows-x86_64/LICENSE-zlib.txt
  tools/prepare_assets.py
  assets/native-sdk42-v1-pal/...       # generated locally / generata localmente

<mod-data>/scene-assets/
  native-assets-v1-pal/...            # generated locally / generata localmente
  prepare-pal.log
  prepare-native.log
```

`<mod-data>` is the host-provided data directory for Space Voyages, distinct
from the installed plugin folder. Generated cache folders may have `-retry-N`
suffixes. Neither cache is shipped in the archive. Keep source game data and
generated output separate. The launcher owns enable state, order and settings
in `plugins.json`; no custom launch script or `--levels` replacement is needed.

`<mod-data>` indica la cartella dati assegnata dall'host a Space Voyages, distinta
dalla mod installata. Le cache possono avere il suffisso `-retry-N` e non sono
incluse nell'archivio. Mantieni separati dati sorgente e output generato.
Il launcher gestisce attivazione, ordine e impostazioni in `plugins.json`;
non serve uno script di avvio o sostituire `--levels`.

## Comandi / Controls

| Tasto / Button | Azione / Action |
| --- | --- |
| Stick sinistro / croce direzionale — Left stick / D-pad | Pilota; tira indietro per salire / Steer; pull back to climb |
| Croce / Cross | Turbo / Boost |
| Quadrato / Square, L1 | Laser di Navetta di Qwark e Caccia Blarg / Lasers on Qwark's Shuttle and Blarg Fighter |
| Triangolo / Triangle | Atterra al prompt della meta sbloccata / Land at an unlocked destination prompt |
| Select | Mappa originale; imposta/togli rotta / Original map; set/clear waypoint |
| Start | Menu navi/pausa; Su/Giù + Croce sceglie, Triangolo/Start riprende / Ship/pause menu; Up/Down + Cross selects, Triangle/Start resumes |

**Comando verticale diretto / Direct pitch** reverses the default pitch direction:
push up to climb. Asteroids, contacts, damage, thruster flames and ship lasers
have separate settings. Original Music/Effects and OpenRAC master volume apply.

## Navi aggiuntive / Extra ships

La preparazione iniziale include tre navi canoniche. Original/Garage richiede
provider e risorse proprie. L'[esempio C99](../examples/ship-provider) aggiunge
**Esploratore / Authored Scout** quando Green è già disponibile: modello e
propulsori sono personalizzati in volo; l'atterraggio usa la nave canonica.

Initial preparation includes three canonical ships. Original/Garage needs its
own provider and resources. The [C99 example](../examples/ship-provider) adds
**Authored Scout / Esploratore** while Green is owned: its hull and hardpoints
are authored flight visuals; native landing uses the canonical ship.
See [SHIP_PROVIDERS.md](SHIP_PROVIDERS.md) for the ABI and limits.
