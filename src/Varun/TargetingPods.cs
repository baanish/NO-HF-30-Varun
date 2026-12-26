using System.Linq;
using HarmonyLib;
using NuclearOption.SavedMission;
using UnityEngine;

namespace Varun;

/// <summary>
/// While the Varun carries its second targeting pod, its one laser lights one more target and its eyes see
/// <see cref="OpticalGain"/> times as far. The game fits weapons on every PC, at spawn and at each change of loadout, so
/// setting both there covers the host, clients and a rearm, and again when the pod comes off with its section covers its
/// loss. The base values stay the prefab's (VarunIntake.cs).
/// </summary>
[HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.SpawnWeapons))]
static class TargetingPods
{
    public const string SecondPod = "baanish_varun_targeting_pod";
    const float OpticalGain = 1.25f;

    public static readonly AccessTools.FieldRef<WeaponManager, Aircraft> Owner = AccessTools.FieldRefAccess<WeaponManager, Aircraft>("aircraft");
    static readonly AccessTools.FieldRef<LaserDesignator, int> MaxTargets = AccessTools.FieldRefAccess<LaserDesignator, int>("maxTargets");
    static readonly AccessTools.FieldRef<TargetDetector, float> VisualRange = AccessTools.FieldRefAccess<TargetDetector, float>("visualRange");
    static readonly AccessTools.FieldRef<TargetDetector, float> Magnification = AccessTools.FieldRefAccess<TargetDetector, float>("magnification");

    public static bool IsVarun(Aircraft? aircraft) => aircraft != null && aircraft.definition != null && aircraft.definition.jsonKey == VarunPlugin.AircraftKey;

    static void Postfix(WeaponManager __instance)
    {
        var aircraft = Owner(__instance);
        if (!IsVarun(aircraft)) return;
        var carriers = __instance.hardpointSets.Where(set => set.mount.WeaponMount != null && set.mount.WeaponMount.jsonKey == SecondPod)
            .SelectMany(set => set.hardpoints).Where(point => point.GetSpawnedPrefab() != null && !point.part.IsDetached()).Select(point => point.part).ToArray();
        foreach (var part in carriers)
        {
            part.OnDetach -= PodLost;
            part.OnDetach += PodLost;
        }
        SetBonuses(aircraft, carriers.Length > 0);
    }

    static void PodLost(UnitPart part)
    {
        part.OnDetach -= PodLost;
        if (part.parentUnit is Aircraft aircraft) SetBonuses(aircraft, false);
    }

    static void SetBonuses(Aircraft aircraft, bool fitted)
    {
        var stock = aircraft.definition.unitPrefab.GetComponent<Aircraft>();
        // A jet that has lost its left cheek has no laser, and one shot down has no eyes.
        var laser = aircraft.GetLaserDesignator();
        if (laser != null) MaxTargets(laser) = MaxTargets(stock.GetComponentInChildren<LaserDesignator>(true)) + (fitted ? 1 : 0);
        if (aircraft.EOTS == null) return;
        var gain = fitted ? OpticalGain : 1f;
        VisualRange(aircraft.EOTS) = VisualRange(stock.EOTS) * gain;
        Magnification(aircraft.EOTS) = Magnification(stock.EOTS) * gain;
    }
}

/// <summary>
/// Leaves newer stations (right intake and conformal tanks) empty in older missions. The game drops a whole loadout that
/// is shorter than the jet's list of stations and flies the default one.
/// </summary>
[HarmonyPatch(typeof(SavedLoadout), nameof(SavedLoadout.CreateLoadout), typeof(WeaponManager))]
static class OlderLoadouts
{
    static void Postfix(WeaponManager weaponManager, Loadout __result)
    {
        if (__result.mounts.Count == 0 || !TargetingPods.IsVarun(TargetingPods.Owner(weaponManager))) return;
        while (__result.mounts.Count < weaponManager.hardpointSets.Length) __result.mounts.Add(Loadout.Mount.Empty);
    }
}

[HarmonyPatch(typeof(SavedWeaponMount), nameof(SavedWeaponMount.GetWeaponMount))]
static class OlderMounts
{
    static bool Prefix(SavedWeaponMount __instance, HardpointSet hardpointSet, ref Loadout.Mount __result)
    {
        if (__instance.Key == VarunMounts.StockKingpin)
        {
            var rack = hardpointSet.weaponOptions.Find(m => m != null && m.jsonKey == VarunMounts.Kingpin);
            if (rack == null) return true;
            __result = new Loadout.Mount(rack);
            return false;
        }
        var retired = __instance.Key == "baanish_eyeball_xl_single" ||
            __instance.Key?.StartsWith("baanish_lrmc", System.StringComparison.Ordinal) == true;
        if (!retired || hardpointSet.hardpoints.Count == 0 ||
            !TargetingPods.IsVarun(hardpointSet.hardpoints[0].transform.GetComponentInParent<Aircraft>(true))) return true;
        __result = Loadout.Mount.Empty;
        return false;
    }
}
