using HarmonyLib;
using UnityEngine;

namespace Varun;

[HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.SpawnWeapons))]
static class MissileRails
{
    static readonly AccessTools.FieldRef<MountedMissile, MountedMissile.RailDirection> Direction =
        AccessTools.FieldRefAccess<MountedMissile, MountedMissile.RailDirection>("railDirection");
    internal static readonly AccessTools.FieldRef<MountedMissile, float> Length = AccessTools.FieldRefAccess<MountedMissile, float>("railLength");
    static readonly AccessTools.FieldRef<MountedMissile, float> Speed = AccessTools.FieldRefAccess<MountedMissile, float>("railSpeed");

    static void Postfix(WeaponManager __instance)
    {
        if (!TargetingPods.IsVarun(TargetingPods.Owner(__instance))) return;
        var tips = __instance.hardpointSets[3];
        foreach (var point in tips.hardpoints)
        {
            var mount = point.GetSpawnedPrefab();
            if (mount == null) continue;
            if (tips.mount.WeaponMount.jsonKey == Armory.KarambitPair)
            {
                mount.transform.localPosition = Vector3.down * 0.08f;
                continue;
            }
            if (tips.mount.WeaponMount.jsonKey == "AAM2_single")
                mount.transform.localPosition = Vector3.down * 0.0112f;
            // The stock pylon is the missile's parent. Keep its transform but draw only the Varun's fixed rail.
            var pylon = mount.transform.Find("pylon");
            if (pylon != null && pylon.TryGetComponent<MeshRenderer>(out var renderer))
                renderer.enabled = false;
            var missile = mount.GetComponentInChildren<MountedMissile>();
            if (missile != null) Direction(missile) = MountedMissile.RailDirection.Forward;
        }

        var centre = __instance.hardpointSets[0];
        var key = centre.mount.WeaponMount?.jsonKey;
        var rack = centre.hardpoints[0].GetSpawnedPrefab();
        if (rack == null) return;
        if (key is not ("AAM2_single" or "AAM2_double")) return;
        foreach (var missile in rack.GetComponentsInChildren<MountedMissile>())
        {
            if (key == "AAM2_double")
            {
                var pylon = missile.transform.parent;
                var seat = pylon.localPosition;
                seat.x = Mathf.Sign(seat.x) * 0.16f;
                pylon.localPosition = seat;
            }
            Direction(missile) = MountedMissile.RailDirection.Down;
            Length(missile) = 1.35f;
            Speed(missile) = 8f;
        }
    }
}
