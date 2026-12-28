using System.Linq;
using HarmonyLib;
using NuclearOption.SavedMission;

namespace Varun;

/// <summary>
/// In Hyperion Strike, every Varun the AI launches carries a Scythe on each wingtip, whichever preset the game picks.
/// Only the host picks AI loads, and the game sends each jet's load to the other players.
/// </summary>
[HarmonyPatch(typeof(AircraftParameters), nameof(AircraftParameters.GetRandomStandardLoadout))]
static class HyperionStrike
{
    const string Mission = "HF-30 Varun - Hyperion Strike";
    const int Wingtips = 3;

    static void Postfix(AircraftDefinition definition, ref StandardLoadout? __result)
    {
        if (__result == null || definition.jsonKey != VarunPlugin.AircraftKey || MissionManager.CurrentMission?.Name != Mission) return;
        var mounts = __result.loadout.mounts.ToList();
        mounts[Wingtips] = new Loadout.Mount(Encyclopedia.WeaponLookup["AAM2_single"]);
        __result = new StandardLoadout { Name = __result.Name, FuelRatio = __result.FuelRatio, loadout = new Loadout(mounts) };
    }
}
