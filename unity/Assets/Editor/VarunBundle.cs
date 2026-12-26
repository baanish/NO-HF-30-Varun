// VarunBundle: builds the .nobp from the mod's assets and only the stock assets they depend on. Blueprinter's own build step
// bundles every imported game asset, which fails in Unity 6: the import holds terrain scenes, and a scene can't share a
// bundle with assets. The pinned Blueprinter (Packages/manifest.json) keeps its per-step methods private, so they are called
// by reflection. The Icarus builds its bundle the same way.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Blueprinter;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;

namespace VarunEditor
{
    public static class VarunBundle
    {
        const string Mod = "varun";
        const string Cache = "BlueprinterCache/Assetbundles";
        const string ManifestPath = BlueprinterSettings.GeneratedFolder + "/patch_manifest.json";

        public static void Build(string displayName, string version, string path)
        {
            Require(ModBuilder.ValidateVersion(version, out _), $"{version} is not a mod version");
            // Unity skips rebuilding an unchanged bundle, so the last one goes first.
            Directory.CreateDirectory(Cache);
            foreach (var old in new[] { path, Cache + "/" + Mod, Cache + "/" + Mod + ".manifest" })
                File.Delete(old);

            var assets = BlueprinterAssets.GetModAssetPaths(Mod);
            var included = Invoke<HashSet<string>>("GetIncludedAssetPaths", (object)assets);
            Require(included != null && PrefabHashWriter.Write(assets), "Blueprinter could not prepare the mod's assets");
            // Unity 6 stores an AudioSource's clip as m_Resource, which this Blueprinter has no runtime name for: without this
            // every stock engine sound on the aircraft stays silent.
            var names = typeof(ModBuilder).GetField("RuntimeMemberPathRemap", BindingFlags.Static | BindingFlags.NonPublic)?.GetValue(null) as Dictionary<string, string>;
            Require(names != null, "Blueprinter's RuntimeMemberPathRemap is gone");
            names["m_Resource"] = "resource";
            var manifest = Invoke<PatchManifest>("BuildPatchManifest", displayName, version, assets, included);
            Require(manifest != null, "Blueprinter could not resolve the stock references");

            BlueprinterAssets.EnsureFolder(BlueprinterSettings.GeneratedFolder);
            File.WriteAllText(ManifestPath, JsonUtility.ToJson(manifest, true), Encoding.UTF8);
            AssetDatabase.ImportAsset(ManifestPath, ImportAssetOptions.ForceUpdate);
            var shipped = assets.Append(ManifestPath).OrderBy(asset => asset, StringComparer.Ordinal).ToArray();
            var stock = AssetDatabase.GetDependencies(shipped, true).Where(BlueprinterAssets.IsGameAssetPath)
                .OrderBy(asset => asset, StringComparer.Ordinal).ToArray();
            Debug.Log(Tag + $"bundling {shipped.Length} mod assets against {stock.Length} stock assets");
            Require(Invoke<bool>("BuildAssetBundles", Cache, Mod, shipped, stock), "the bundle build failed; the reason is above in the log");

            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.Copy(Cache + "/" + Mod, path);
            Debug.Log(Tag + $"built {path} ({new FileInfo(path).Length} bytes)");
        }

        static T Invoke<T>(string name, params object[] arguments)
        {
            var method = typeof(ModBuilder).GetMethod(name, BindingFlags.Static | BindingFlags.NonPublic, null, arguments.Select(argument => argument.GetType()).ToArray(), null);
            Require(method != null, $"Blueprinter's ModBuilder.{name} is gone");
            return (T)method.Invoke(null, arguments);
        }
    }
}
