using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace Varun;

/// <summary>
/// Shuts the big cover of one Varun gear leg once the gear has locked down, and holds the leg still on the way up until its
/// cover is open again, since a main leg would fold through it. The game holds every gear door open while the gear is down,
/// opens them before the leg drops and shuts them after it is stowed; it still does all of that. Each PC runs this from its
/// own copy of the gear state, and it costs nothing between moves.
/// </summary>
public sealed class GearCovers : MonoBehaviour
{
    // The game's own doors take a second too.
    const float MoveSeconds = 1f;

    static readonly AccessTools.FieldRef<LandingGear, float> FoldSpeed = AccessTools.FieldRefAccess<LandingGear, float>("foldSpeed");

    LandingGear gear = null!;
    LandingGear.GearDoor cover = null!;
    Aircraft aircraft = null!;
    LandingGear.GearState state;
    float foldSpeed;
    float opening;
    float target;

    /// <summary>How far open the cover stands, 0 to 1, whoever moved it.</summary>
    public float CoverOpening => Quaternion.Angle(Quaternion.Euler(cover.closedAngle), cover.transform.localRotation)
        / Quaternion.Angle(Quaternion.Euler(cover.closedAngle), Quaternion.Euler(cover.openAngle));

    /// <summary>How far the leg has folded, in degrees from locked down.</summary>
    public float LegFold => Quaternion.Angle(Quaternion.identity, transform.parent.localRotation);

    void OnSetGear(Aircraft.OnSetGear change)
    {
        var before = state;
        state = change.gearState;
        enabled = false;
        // A leg that broke off leaves its cover where it was.
        if (gear == null) return;
        FoldSpeed(gear) = state == LandingGear.GearState.Retracting ? 0f : foldSpeed;
        if (state == LandingGear.GearState.LockedExtended)
        {
            // A jet that starts with its gear down starts with the covers shut.
            opening = before == LandingGear.GearState.Extending ? 1f : 0f;
            cover.Animate(opening);
        }
        if (state != LandingGear.GearState.LockedExtended && state != LandingGear.GearState.Retracting) return;
        target = state == LandingGear.GearState.Retracting ? 1f : 0f;
        enabled = true;
    }

    void Update()
    {
        opening = Mathf.MoveTowards(opening, target, Time.deltaTime / MoveSeconds);
        cover.Animate(opening);
        if (opening != target) return;
        if (gear != null) FoldSpeed(gear) = foldSpeed;
        enabled = false;
    }

    void OnDestroy()
    {
        if (aircraft != null) aircraft.onSetGear -= OnSetGear;
        GearDampers.Remove(gear);
    }

    [HarmonyPatch(typeof(LandingGear), "Awake")]
    static class AddToVarunLegs
    {
        static readonly AccessTools.FieldRef<LandingGear, List<LandingGear.GearDoor>> Doors = AccessTools.FieldRefAccess<LandingGear, List<LandingGear.GearDoor>>("gearDoors");
        static readonly AccessTools.FieldRef<LandingGear, float> FoldDegrees = AccessTools.FieldRefAccess<LandingGear, float>("foldDegrees");
        static readonly AccessTools.FieldRef<LandingGear, Aircraft> Owner = AccessTools.FieldRefAccess<LandingGear, Aircraft>("aircraft");

        // After the leg's own Awake, so the leg hears of each change of gear state first.
        static void Postfix(LandingGear __instance)
        {
            var cover = Doors(__instance).FirstOrDefault(door => door.transform != null && door.transform.parent.name.StartsWith("doorMount_Cover_"));
            if (cover == null) return;
            var covers = __instance.gameObject.AddComponent<GearCovers>();
            covers.enabled = false;
            covers.gear = __instance;
            GearDampers.Add(__instance);
            covers.cover = cover;
            covers.foldSpeed = FoldSpeed(__instance);
            covers.aircraft = Owner(__instance);
            covers.aircraft.onSetGear += covers.OnSetGear;
            // The game locks the gear by the clock: its own second for the doors, the fold, and now the wait for the cover.
            covers.aircraft.RegisterGearTiming(Mathf.Abs(FoldDegrees(__instance)) / covers.foldSpeed + 1f + MoveSeconds);
        }
    }
}
