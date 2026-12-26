// VarunLiveries: the liveries the aircraft menu offers, as unity/Airframe/liveries/liveries.json lists them.
// A mission saves a jet's livery as its place in that list, so new liveries go at the end and the order never changes.
// A side's default is the first livery it can use, so each side's own comes before the ones open to both (side "").
// colour is the paint's main sRGB colour, which the game gives to pylons and tanks. A livery whose texture is not in the
// folder yet wears the grey skin and keeps its place.

using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    static class VarunLiveries
    {
        const string Factions = "Assets/Blueprinter/_donotship/MonoBehaviour/";

        [Serializable] class Livery { public string name, side, texture; public byte[] colour; public float gloss; }
        [Serializable] class Listing { public Livery[] liveries; }

        public static void Apply(Texture2D greySkin)
        {
            var source = VarunAirframe.Source + "/liveries/";
            var liveries = JsonUtility.FromJson<Listing>(File.ReadAllText(source + "liveries.json")).liveries;
            var strays = Directory.GetFiles(source, "*.png").Select(Path.GetFileNameWithoutExtension).Except(liveries.Select(l => l.texture)).ToList();
            Require(strays.Count == 0, "liveries.json names no livery for " + string.Join(", ", strays));

            var folder = VarunBuild.Folder + "/Liveries";
            Require(AssetDatabase.DeleteAsset(folder), $"could not delete {folder}");
            AssetDatabase.CreateFolder(VarunBuild.Folder, "Liveries");
            Edit(AssetDatabase.LoadMainAssetAtPath(VarunBuild.ParametersPath), parameters =>
            {
                var list = Property(parameters, "liveries");
                list.arraySize = liveries.Length;
                for (var i = 0; i < liveries.Length; i++)
                {
                    var livery = liveries[i];
                    var painted = File.Exists(source + livery.texture + ".png");
                    if (!painted)
                        Debug.Log(Tag + $"WARNING: no {livery.texture}.png yet, so {livery.name} wears the grey skin");
                    var data = ScriptableObject.CreateInstance("LiveryData");
                    Require(data != null, "the game assembly has no LiveryData");
                    var path = $"{folder}/{livery.texture}_data.asset";
                    AssetDatabase.CreateAsset(data, path);
                    Edit(data, so =>
                    {
                        Property(so, "Texture").objectReferenceValue = painted ? VarunAirframe.ImportPaint(source + livery.texture + ".png") : greySkin;
                        Property(so, "Glossiness").floatValue = livery.gloss;
                        Property(so, "Colors").arraySize = 1;
                        Property(so, "Colors.Array.data[0].Color").colorValue = new Color32(livery.colour[0], livery.colour[1], livery.colour[2], 255);
                        Property(so, "Colors.Array.data[0].Count").intValue = 1;
                    });
                    var entry = list.GetArrayElementAtIndex(i);
                    entry.FindPropertyRelative("name").stringValue = livery.name;
                    entry.FindPropertyRelative("faction").objectReferenceValue = Side(livery.side);
                    entry.FindPropertyRelative("assetReference.m_AssetGUID").stringValue = AssetDatabase.AssetPathToGUID(path);
                    entry.FindPropertyRelative("assetReference.m_SubObjectName").stringValue = "";
                }
            });
            Debug.Log(Tag + $"liveries: {string.Join(", ", liveries.Select(l => l.name))}");
        }

        static Object Side(string side)
        {
            if (side == "")
                return null;
            Require(side == "BDF" || side == "PALA", $"liveries.json has an unknown side {side}");
            var faction = AssetDatabase.LoadMainAssetAtPath(Factions + (side == "BDF" ? "Boscali" : "Primeva") + "_PLACEHOLDER.asset");
            Require(faction != null, $"the import has no faction asset for {side}");
            return faction;
        }
    }
}
