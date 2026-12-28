using System.Collections.Generic;
using System.IO;
using System.Linq;
using BepInEx.Configuration;
using HarmonyLib;
using NuclearOption.SavedMission;
using UnityEngine;

namespace Varun;

/// <summary>
/// Lists the missions in <c>src/Varun/Missions</c> on the Missions tab beside the game's own. The build embeds each file
/// under its name, which is the name the list and its on/off setting show.
/// </summary>
[HarmonyPatch(typeof(MissionGroup.ResourceGroup))]
static class VarunMissions
{
    static Dictionary<string, ConfigEntry<bool>> listed = null!;

    public static void Install(ConfigFile config) =>
        listed = typeof(VarunMissions).Assembly.GetManifestResourceNames().ToDictionary(name => name, name => config.Bind("Missions", name, true,
            "Show this mission in the game's mission list. Takes effect the next time the list opens"));

    [HarmonyPostfix, HarmonyPatch(MethodType.Constructor, typeof(string), typeof(string))]
    static void Add(MissionGroup.ResourceGroup __instance, string path, ref TextAsset[] ___assets, ref MissionKey[] ___names)
    {
        if (path != "Missions") return;
        var added = listed.Keys.Select(name =>
        {
            using var reader = new StreamReader(typeof(VarunMissions).Assembly.GetManifestResourceStream(name));
            return new TextAsset(reader.ReadToEnd()) { name = name };
        }).ToArray();
        ___assets = ___assets.Concat(added).ToArray();
        ___names = ___names.Concat(added.Select(asset => new MissionKey(asset.name, __instance))).ToArray();
    }

    [HarmonyPostfix, HarmonyPatch(nameof(MissionGroup.GetMissions))]
    static void Hide(ref IEnumerable<MissionKey> __result) =>
        __result = __result.Where(key => !listed.TryGetValue(key.Key, out var entry) || entry.Value);
}
