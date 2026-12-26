using HarmonyLib;
using UnityEngine;

namespace Varun;

[HarmonyPatch]
static class ConformalTank
{
    const string Key = "baanish_varun_conformal_tank";
    const int Station = 6;
    static readonly AccessTools.FieldRef<FuelTank, float> Capacity = AccessTools.FieldRefAccess<FuelTank, float>("fuelCapacity");

    static float FuelCapacity(HardpointSet station)
    {
        var mount = station.mount.WeaponMount;
        return mount != null && mount.jsonKey == Key ? mount.mass - mount.emptyMass : 0f;
    }

    // The conformal tank and the fuselage cell share a part. Extending that cell keeps stock damage, refuelling,
    // gauges and mass accounting, including the preview. SpawnWeapons runs on each peer after a loadout change.
    [HarmonyPostfix, HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.SpawnWeapons))]
    static void Fit(WeaponManager __instance)
    {
        var aircraft = TargetingPods.Owner(__instance);
        if (!TargetingPods.IsVarun(aircraft)) return;
        var station = __instance.hardpointSets[Station];
        var extra = station.hardpoints[0].GetSpawnedPrefab() != null ? FuelCapacity(station) : 0f;
        var fitted = extra > 0f;
        var cell = aircraft.GetComponent<FuelTank>();
        var original = aircraft.definition.unitPrefab.GetComponent<FuelTank>().GetCapacity();
        var capacity = original + extra;
        if (cell.GetCapacity() == capacity) return;

        Capacity(cell) = capacity;
        aircraft.RecalcFuelCapacity();
        foreach (var hit in aircraft.GetComponents<MeshCollider>())
            if (hit.sharedMesh.name.StartsWith("varun_Hull_FuelTank_"))
                hit.enabled = fitted;
        if (fitted)
            cell.Refuel((cell.fuelMass + extra * aircraft.fuelLevel) / capacity);
        else
        {
            var removed = Mathf.Max(0f, cell.fuelMass - original * aircraft.fuelLevel);
            cell.fuelMass -= removed;
            station.hardpoints[0].ModifyMass(-removed);
        }
    }

    [HarmonyPostfix, HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.ReturnWeapons))]
    static void Returned(WeaponManager __instance) => Fit(__instance);

    // Only the owner draws fuel. Leave any part of a draw that crosses the boundary to the stock distribution.
    [HarmonyPrefix, HarmonyPatch(typeof(Aircraft), nameof(Aircraft.UseFuel))]
    static void Draw(Aircraft __instance, ref float fuelDrawn)
    {
        if (!__instance.LocalSim || !TargetingPods.IsVarun(__instance)) return;
        var extra = FuelCapacity(__instance.weaponManager.hardpointSets[Station]);
        if (extra <= 0f) return;
        var cell = __instance.GetComponent<FuelTank>();
        var remaining = cell.fuelMass - (cell.GetCapacity() - extra) * __instance.fuelLevel;
        if (remaining <= 0f) return;
        var draw = Mathf.Min(fuelDrawn, remaining);
        cell.UseFuel(draw);
        fuelDrawn -= draw;
    }
}
