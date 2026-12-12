# Guida rapida / Quick start

**Space Voyages 0.9.0-preview.5 · Windows x64 · official public SDK 1.42**

[Italiano](#italiano) · [English](#english) · [Comandi / Controls](#comandi--controls)

[Download the complete Windows ZIP](https://github.com/noire342/openrac-mods/releases/tag/space-voyages-v0.9.0-preview.5).

## Italiano

Usa OpenRAC per Windows x64, canale di sviluppo ufficiale, API mod 1.42 e il
tuo disco PAL Europa v2.00 (`SCES_509.16`) importato con il launcher.
Conserva una copia dei salvataggi prima di provare la preview.

1. Importa `space-voyages-0.9.0-preview.5-windows-x86_64.zip` da **Mods → Add a mod**.
   Chiudi OpenRAC. Installa Python 3.12 per Windows se manca.
2. Apri PowerShell nella cartella **installata** `<dati gioco>\plugins\space-voyages`,
   dove trovi `openrac-mod.json`. Esegui i due comandi qui sotto. Il primo
   installa Pillow da PyPI. Il secondo prepara le risorse dal tuo disco e
   avvia il convertitore audio locale incluso nel pacchetto.
3. Attendi il messaggio `PAL caches verified`. Riavvia OpenRAC, abilita Mods
   e Space Voyages e lascia vuota **Cartella risorse**. Sali su una nave già
   ottenuta e premi Croce. I viaggi obbligatori della storia rimangono invariati.
4. Se l'ISO è altrove, usa il comando con `--data` riportato sotto indicando
   il percorso reale. Se una cache manca o è danneggiata, ripeti il secondo
   comando a gioco chiuso. I dati precedenti rimangono intatti.

## English

Use the official OpenRAC Windows x64 development channel with public mod
API 1.42 and your own PAL Europe v2.00 disc (`SCES_509.16`) imported through
the launcher. Back up your saves before trying this preview.

1. Import `space-voyages-0.9.0-preview.5-windows-x86_64.zip` through **Mods → Add a mod**.
   Close OpenRAC. Install Python 3.12 for Windows if needed.
2. Open PowerShell in the **installed** `<game-data>\plugins\space-voyages`
   folder containing `openrac-mod.json`. Run the two commands below. The first
   installs Pillow from PyPI. The second reads your disc and runs the bundled
   offline audio renderer.
3. Wait for `PAL caches verified`. Restart OpenRAC, enable Mods and Space Voyages,
   and leave **Scene assets folder** empty. Board an acquired ship and press
   Cross. Mandatory story trips retain native travel.
4. For a different ISO location use the `--data` example below with your actual
   path. For missing or damaged caches, close the game and repeat the second
   command. Existing directories are preserved.

## Preparazione / Setup

```powershell
py -3.12 -m pip install -r tools/requirements-assets-build.txt
py -3.12 tools/prepare_local.py
```

ISO in un altro percorso / ISO at another location

```powershell
py -3.12 tools/prepare_local.py --data "D:\Discs\disc.iso"
```

## Cartelle / Folders

```text
<game-data>/
  iso_data/rac1/disc.iso
  plugins/space-voyages/
    openrac-mod.json
    lib/windows-x86_64/space_voyages.dll
    tools/prepare_local.py
    tools/windows-x86_64/space_native_audio_bake.exe
    assets/native-assets-v1-pal/
    assets/native-sdk42-v1-pal/
```

La preparazione richiede diversi minuti, circa 2 GiB temporanei e permessi di
scrittura nella cartella installata. Le due cache restano sul PC. Il gioco
non avvia Python. Ripeti la preparazione se un aggiornamento rimuove le cache.

Setup takes several minutes, roughly 2 GiB of temporary space and write access
to the installed folder. Keep both generated caches private. The game does not
start Python. Repeat setup if a mod update removes the caches. See the
[cache guide](ASSET_PREPARATION.md) and [validation record](VALIDATION.md).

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
