# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["UnityPy"]
# ///
"""Fail when a built bundle ships a model, texture, sound, font or shader that is not the Varun's own, or draws two tail hooks.

  uv run tools/check_bundle.py build/varun_0.1.0.nobp

The Varun's own assets are named varun_*. Anything else of these types is a stock game asset that was copied in instead
of being linked from the player's game at load. The exceptions are three plain UI sprites that Unity ships with every editor:
the cockpit screen uses them and Unity copies its built-in assets into any bundle, so they are allowed by exact pixels.
"""
import collections
import hashlib
import sys

import UnityPy

ART = {"Mesh", "Texture2D", "Texture2DArray", "Cubemap", "Sprite", "AudioClip", "VideoClip", "Font", "Shader"}
UNITY_BUILT_IN = {
    "Background": "e6ff2b9a177147e55c458b7223867c73dfe7906de038f77b35336b92529af105",
    "InputFieldBackground": "3ef0b67a5ccf995370f9adbe4e8b001c848a745f1a57a1801c97c721cd18caae",
    "UISprite": "21471981b351eb0c1bc8d167e3d061b977c953ad7692243d1772dc1ecd84a79d",
}


def allowed(kind, asset):
    if asset.m_Name.startswith("varun_"):
        return True
    if kind == "Sprite":
        return asset.m_Name in UNITY_BUILT_IN and allowed("Texture2D", asset.m_RD.texture.read())
    return kind == "Texture2D" and hashlib.sha256(asset.image.tobytes()).hexdigest() == UNITY_BUILT_IN.get(asset.m_Name)


objects = list(UnityPy.load(sys.argv[1]).objects)
if not objects:
    sys.exit(f"BUNDLE FAIL: no objects read from {sys.argv[1]}")
print(", ".join(f"{name} {count}" for name, count in collections.Counter(o.type.name for o in objects).most_common()))
foreign = [f"{o.type.name} {o.read().m_Name}" for o in objects if o.type.name in ART and not allowed(o.type.name, o.read())]
if foreign:
    sys.exit(f"BUNDLE FAIL: {len(foreign)} assets that are not the Varun's: {', '.join(foreign[:20])}")
hook = {o.path_id for o in objects if o.type.name == "Mesh" and o.read().m_Name == "varun_Hook"}
drawn = sum(o.type.name == "MeshFilter" and o.read().m_Mesh.m_PathID in hook for o in objects)
if drawn != 1:
    sys.exit(f"BUNDLE FAIL: {drawn} tail hooks drawn, not 1")
print("BUNDLE PASS: no stock models, textures, sounds, fonts or shaders")
