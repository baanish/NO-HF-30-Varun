using BepInEx.Bootstrap;
using HarmonyLib;
using NuclearOption.SavedMission;
using UnityEngine;

namespace Varun;

static class Armory
{
    public const string Guid = "dev.baanish.karambit";
    public const string KarambitPair = "baanish_karambit_2_external";
    const string Lance = "baanish_agk4_lance_4pod";

    public static void Install(Harmony harmony, System.Reflection.MethodInfo ops)
    {
        if (!Chainloader.PluginInfos.TryGetValue(Guid, out var plugin) || plugin.Metadata.Version < new System.Version(0, 8, 0)) return;
        harmony.Patch(ops, postfix: new HarmonyMethod(typeof(Armory), nameof(AddMounts)));
        harmony.Patch(AccessTools.Method(typeof(Hardpoint), nameof(Hardpoint.SpawnMount)),
            postfix: new HarmonyMethod(typeof(Armory), nameof(Fit)));
    }

    static void AddMounts()
    {
        if (!Encyclopedia.Lookup.TryGetValue(VarunPlugin.AircraftKey, out var jet)) return;
        var sets = jet.unitPrefab.GetComponentInChildren<WeaponManager>(true).hardpointSets;
        void Add(string key, params int[] stations)
        {
            if (!Encyclopedia.WeaponLookup.TryGetValue(key, out var mount)) return;
            foreach (var station in stations)
            {
                var options = sets[station].weaponOptions;
                if (!options.Contains(mount)) options.Add(mount);
            }
        }

        Add(KarambitPair, 0, 1, 2, 3);
        Add("baanish_karambit_4_external", 0, 1, 2);
        Add("baanish_karambit_6_external", 2);
        Add(Lance, 0, 1, 2);
    }

    static void Fit(GameObject __result, Aircraft aircraft, Loadout.Mount mount, HardpointSet hardpointSet)
    {
        if (__result == null || !TargetingPods.IsVarun(aircraft) || mount.WeaponMount.jsonKey != Lance) return;
        if (hardpointSet == aircraft.weaponManager.hardpointSets[0]) __result.transform.localPosition = Vector3.back * 0.15f;
        foreach (var rocket in __result.GetComponentsInChildren<MountedMissile>())
            MissileRails.Length(rocket) = 4.2f;
    }
}
