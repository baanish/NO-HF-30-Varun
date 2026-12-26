using System.Collections.Generic;
using HarmonyLib;
using UnityEngine;

namespace Varun;

/// <summary>
/// Limits the damper force of the Varun's legs. The game multiplies the wheel's speed along the normal of whatever its ground
/// ray hit by the damping rate, without a limit. Where the ray meets a side face, such as the end of a carrier's ramp or the
/// box round an arresting wire, that speed is the jet's own, and one physics step of the result can spin the jet round. A
/// pull larger than the spring's push also turns tyre friction backwards. Stock aircraft keep the game's own force.
/// </summary>
static class GearDampers
{
    // m/s. Above the sink any leg survives, so a real landing never reaches it.
    const float MostSink = 12f;

    static readonly AccessTools.FieldRef<LandingGear, float> DampingForce = AccessTools.FieldRefAccess<LandingGear, float>("dampingForce");
    static readonly AccessTools.FieldRef<LandingGear, float> CompressionForce = AccessTools.FieldRefAccess<LandingGear, float>("compressionForce");
    static readonly AccessTools.FieldRef<LandingGear, float> DampingRate = AccessTools.FieldRefAccess<LandingGear, float>("dampingRate");

    static readonly HashSet<LandingGear> VarunLegs = new();

    public static void Add(LandingGear leg) => VarunLegs.Add(leg);

    public static void Remove(LandingGear leg) => VarunLegs.Remove(leg);

    static void Limit(LandingGear leg)
    {
        if (VarunLegs.Contains(leg)) DampingForce(leg) = Mathf.Clamp(DampingForce(leg), -CompressionForce(leg), MostSink * DampingRate(leg));
    }

    // The first store of compressionForce comes right after the step's dampingForce and before either is used.
    [HarmonyPatch(typeof(LandingGear), "FixedUpdate")]
    static class LimitEachStep
    {
        static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> code)
        {
            var spring = AccessTools.Field(typeof(LandingGear), "compressionForce");
            var done = false;
            foreach (var step in code)
            {
                yield return step;
                if (done || !step.StoresField(spring)) continue;
                done = true;
                yield return new CodeInstruction(System.Reflection.Emit.OpCodes.Ldarg_0);
                yield return CodeInstruction.Call(typeof(GearDampers), nameof(Limit));
            }
        }
    }
}
