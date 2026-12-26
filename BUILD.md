# Build the HF-30 Varun

The mod has two independent builds: the BepInEx plugin (`Varun.dll`) and the Blueprinter bundle (`varun_0.1.0.nobp`). You can build either one by itself. Run all commands below from the repository root on Windows.

## Plugin

You will need the .NET SDK, PowerShell 7 and a Nuclear Option install with BepInEx 5 (Windows x64). Copy `tools/local-paths.example.json` to `tools/local-paths.json` and point `game` to the folder containing `NuclearOption.exe`, using forward slashes in the JSON paths.

```powershell
pwsh -NoProfile -File tools/Build-Varun.ps1 -Only plugin
```

This outputs `build/plugin/Varun.dll`. References are read directly from your game install, so you don't need Unity or Armory just to compile the plugin.

## Bundle

The Unity project builds the aircraft from the meshes, textures and cockpit video in `unity/Airframe`, along with the recordings in `unity/Audio`. Because Blueprinter links stock parts to the player's game at load time, building the bundle requires your own local game import to create those references.

1. Install Unity 6000.3.28f1 and set `unity` in `tools/local-paths.json` to your `Unity.exe` path.
2. In [AssetRipper](https://github.com/AssetRipper/AssetRipper) 2.0, set **Script Content Level** to **Level 1** and **Script Export Format** to **Decompilation**, then open `NuclearOption.exe` and export everything as a Unity project outside this repository.
3. Extract the [Blueprinter Unity project](https://github.com/nikkorap/NOBlueprinter-Editor/releases) into a separate folder named `unity` (not this repo's `unity` folder), and set `gameImport` in `tools/local-paths.json` to its **parent** folder.
4. Open that project in Unity. Under **Blueprinter > Project Setup**, enter the game version, import game assemblies from `NuclearOption.exe`, and import game assets from the AssetRipper export's `ExportedProject/Assets`. Import TMP Essentials, but skip Examples & Extras. Run **Refresh Op References**, then **Build _donotship**, and close Unity.
5. Link the game import, build the bundle, and use [uv](https://docs.astral.sh/uv/) to check the bundle for stock assets:

```powershell
pwsh -NoProfile -File tools/Link-GameImport.ps1
pwsh -NoProfile -File tools/Build-Varun.ps1 -Only bundle
uv run tools/check_bundle.py build/varun_0.1.0.nobp
```

Each build runs `unity/Assets/Editor/VarunBuild.cs` to generate the aircraft under `unity/Assets/Blueprinter/Mods/varun`, writing logs to `build/logs`. Before removing this checkout, run `pwsh -NoProfile -File tools/Link-GameImport.ps1 -Unlink` so a recursive delete can't follow the junctions into your game import.

## Change the art or sounds

The exported art and audio files are already in the repository, so you only need these steps if you want to regenerate them:

- Follow the [Blender guide](docs/blender.md) to generate and paint the airframe, then run `uv run tools/export_airframe.py` before `uv run tools/export_cockpit.py` (the cockpit uses the forward fuselage position in `varun.json`).
- After a shape change, run `uv run tools/draw_displays.py` to update the map icon and cockpit diagrams.
- Run `uv run tools/boot_video.py` to regenerate the cockpit startup sequence.
- Follow the [sound credits](unity/Audio/CREDITS.md) for the source recordings and the command to cut the WAV files.

## Package

Once both parts are built, put the DLL and bundle in the same folder and run the packager with Python 3.10 or later. Its arguments are that folder, the practice mission folder, an output directory and the game version shown in the main menu:

```powershell
Copy-Item build/plugin/Varun.dll build/
python tools/package_release.py build "missions/HF-30 Varun - First Flight" build/release 0.35.4
```

This writes a flat NOMM ZIP, a manual install ZIP, a mission ZIP and `SHA256SUMS.txt`.
