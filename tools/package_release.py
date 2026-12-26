"""Pack a tested bundle and plugin into the release archives. Publishes nothing.

  python tools/package_release.py <folder with Varun.dll and the .nobp> <first flight mission folder> <output folder> <game version>

Writes HF-30-Varun-v<version>-nomm.zip (flat, the first release asset), -plugin-only.zip (extracted beside NuclearOption.exe),
-practice-mission.zip and SHA256SUMS.txt. The same files always give the same archive bytes. Take the game version from
the game's main menu: it fills @GAME_VERSION@ in the player README and changelog.
"""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ID = "baanish.varun"
BLUEPRINTER = "2.2.2"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def archive(path, prefix, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name in sorted(files):
            entry = zipfile.ZipInfo(prefix + name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(entry, files[name])


def text(path, game):
    return (REPO / path).read_text(encoding="utf-8").replace("@GAME_VERSION@", game).encode()


def package(built, mission, out, game):
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?", game):
        sys.exit(f"PACKAGE FAIL: {game!r} is not a game version")
    version = re.search(r"<Version>([^<]+)</Version>", (REPO / "src/Varun/Varun.csproj").read_text(encoding="utf-8")).group(1)
    if f'"HF-30 Varun", "{version}"' not in (REPO / "src/Varun/VarunPlugin.cs").read_text(encoding="utf-8"):
        sys.exit(f"PACKAGE FAIL: VarunPlugin.cs does not say version {version}")
    bundle = f"varun_{version}.nobp"
    dll = (built / "Varun.dll").read_bytes()
    meta = {"id": ID, "artifact": {
        "fileName": "Varun.dll", "version": version, "category": "preRelease", "type": "plugin", "gameVersion": game, "downloadUrl": "",
        "hash": "sha256:" + sha256(dll), "dependencies": [{"id": "com.nikkorap.blueprinter", "version": BLUEPRINTER}]}}
    files = {
        "Varun.dll": dll, bundle: (built / bundle).read_bytes(), "meta.json": (json.dumps(meta, indent=2) + "\n").encode(),
        "README.md": text("docs/player/README.md", game), "CHANGELOG.md": text("CHANGELOG.md", game), "LICENSE": text("LICENSE", game),
        "SOUND-CREDITS.md": text("unity/Audio/CREDITS.md", game),
    }
    out.mkdir(parents=True, exist_ok=True)
    name = f"HF-30-Varun-v{version}"
    archives = [out / f"{name}-nomm.zip", out / f"{name}-plugin-only.zip", out / f"{name}-practice-mission.zip"]
    archive(archives[0], "", files)
    archive(archives[1], f"BepInEx/plugins/{ID}/", files)
    archive(archives[2], mission.name + "/", {file.name: file.read_bytes() for file in mission.iterdir()})
    sums = "".join(f"{sha256(path.read_bytes())}  {path.name}\n" for path in archives)
    (out / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
    print(sums + f"PACKAGE PASS: {name} for Nuclear Option {game}")


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
