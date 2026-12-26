# HF-30 Varun

The HF-30 Varun is a small twin-engine strike fighter for PALA in Nuclear Option that operates from both runways and the Hyperion. Its right intake station takes either a twin 20 mm gun or a second targeting pod.

## Install

Version 0.1.0 is a pre-release for Nuclear Option 0.35.4 and requires BepInEx 5 plus [Blueprinter 2.2.2 or later](https://github.com/nikkorap/NOBlueprinter-Releases/releases).

1. Close the game, install BepInEx 5 next to `NuclearOption.exe`, and place Blueprinter in `BepInEx/plugins/`.
2. Extract `HF-30-Varun-v0.1.0-plugin-only.zip` next to `NuclearOption.exe`. This creates `BepInEx/plugins/baanish.varun/` (keep the DLL and `.nobp` file together in that folder).
3. Launch the game and check `BepInEx/LogOutput.log` for `HF-30 Varun 0.1.0 (baanish.varun)`.

To update later, delete `BepInEx/plugins/baanish.varun/` before extracting the new version. Deleting that folder also uninstalls the mod.

## At a glance

| | |
|---|---|
| Price and rank | $40M, rank 2 |
| Length and span | 14.3 m and 9.0 m |
| Weight | 7,000 kg empty, 12,000 kg maximum |
| Fuel | 1,900 kg (2,900 kg with the conformal tank) |
| Engines | Two, 72 kN combined dry and 108 kN with afterburner |
| Radar range setting | 26 km (compared to 40 km on the Revoker) |
| Liveries | BDF Matte Gray, PALA Matte Black, PALA Navy, Sea Mist, Blue Reef, Flight Test |

## First flight

The practice mission is a separate download. Extract `HF-30-Varun-v0.1.0-practice-mission.zip` into `%USERPROFILE%\AppData\LocalLow\Shockfront\NuclearOption\Missions\`, then pick **HF-30 Varun - First Flight** among your own missions. Join PALA and choose Broken Atoll Airbase for the runway or the Hyperion for the ramp.

By default, PALA gets one Varun for every two Compasses across its starting reserve and factory deliveries. The host can turn this off (taking effect from the next mission load) via **Missions > StockMissionSupply** in `BepInEx/config/baanish.varun.cfg`. Missions that set their own Varuns are unaffected.

## Loadouts

The default **Naval strike** preset carries four AGM-68, six AGM-48, two IRM-S2 and the second targeting pod. Four other presets are available: Deck patrol, Anti-ship, Bomber and Ground strike.

Under each wing sit two pylons, with a missile rail on each wingtip that can also carry one stock Eyeball Mk.II. The centreline takes Kingpin x12, among other options. Armory 0.8.0 or later is optional; with it installed, the SAAM-18 Karambit and AGK-4 Lance also appear.

The left intake always carries a targeting pod. Fitting a second pod under the right intake (instead of the twin 20 mm gun) lets you lase two targets at once instead of one and increases optical range by 25%. If you lose the right pod, you drop back to one target and normal optical range.

You can also fit a conformal fuel tank along the spine. Its fuel burns first, and it can't be dropped.

## Flying it

- Uses the game's own controls, with no extra keys to bind.
- Airbrakes open at zero throttle.
- Like the Compass, the tail hook lowers itself on a low, slow approach. Every preset includes it; keep it fitted if you plan to land on a carrier.
- Both engines take damage separately, and the jet can fly on one.

## Credits

The custom models and art are AI-made, since I don't have the skills to make them myself. Human-made contributions are welcome.

Sounds are edited from public domain and CC0 recordings; see [the sound credits](unity/Audio/CREDITS.md) for the full list. [Blueprinter](https://github.com/nikkorap/NOBlueprinter-Releases) is by nikkorap, and Nuclear Option belongs to Shockfront.

Released under the MIT licence (see `LICENSE`).

[Changelog](CHANGELOG.md) | [Build the mod](BUILD.md) | [Blender model](docs/blender.md)
