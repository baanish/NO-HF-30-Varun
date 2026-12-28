using System.Collections.Generic;
using System.Linq;
using BepInEx.Configuration;
using HarmonyLib;
using NuclearOption.Networking;
using NuclearOption.SavedMission;
using NuclearOption.SavedMission.Outcomes;
using static Varun.VarunPlugin;

namespace Varun;

[HarmonyPatch]
static class PrimevaSupply
{
    const string Compass = "trainer";
    static ConfigEntry<bool> enabled = null!;
    static FactionHQ? primeva;
    static AircraftDefinition? varun;
    static int remainder;

    public static void Install(ConfigFile config)
    {
        enabled = config.Bind("Missions", "StockMissionSupply", true,
            "In missions with Compasses, give PALA one Varun for every two Compasses across its starting reserve and factory deliveries. Missions that set their own Varuns are unaffected. The host's setting applies from the next mission load");
    }

    // ServerMissionStart runs once after the HQ has loaded its inventory and before its first deployment.
    [HarmonyPostfix, HarmonyPatch(typeof(NetworkManagerNuclearOption), nameof(NetworkManagerNuclearOption.ServerMissionStart))]
    static void SplitReserve(Mission mission)
    {
        primeva = null;
        varun = null;
        remainder = 0;
        if (!enabled.Value || GameManager.gameState == GameState.Editor
            || mission.aircraft.Any(a => a.type == AircraftKey)
            || mission.buildings.Any(b => b.factoryOptions?.productionType == AircraftKey)
            || mission.factions.Any(f => f.restrictions?.aircraft?.Contains(AircraftKey) == true || f.supplies.Any(s => s.UnitType == AircraftKey))
            || mission.outcomes.Any(o => o is RestrictionSavedOutcome r && r.restrictionNames?.Contains(AircraftKey) == true
                                      || o is ModifyFactorySavedOutcome m && m.productionType.IsOverride && m.productionType.Value == AircraftKey))
            return;

        var hq = FactionRegistry.GetAllHQs().FirstOrDefault(h => h.faction?.factionName == FactionHelper.Primeva);
        if (hq == null || !hq.IsServer || !Encyclopedia.Lookup.TryGetValue(AircraftKey, out var definition)
            || definition is not AircraftDefinition jet || hq.AircraftSupply.ContainsKey(jet))
            return;

        primeva = hq;
        varun = jet;
        if (!Encyclopedia.Lookup.TryGetValue(Compass, out var stock) || stock is not AircraftDefinition trainer
            || !hq.AircraftSupply.TryGetValue(trainer, out var supply) || supply.Count <= 0)
            return;

        remainder = supply.Count % 3;
        var count = supply.Count / 3;
        if (count == 0) return;
        hq.ModifyUnitSupply(trainer, -count);
        hq.ModifyUnitSupply(jet, count);
    }

    // Only count completed factory deliveries. Returns, purchases and reservations also call AddSupplyUnit.
    [HarmonyTranspiler, HarmonyPatch(typeof(Factory), "Produce")]
    static IEnumerable<CodeInstruction> FactoryDeliveries(IEnumerable<CodeInstruction> instructions) =>
        instructions.MethodReplacer(AccessTools.Method(typeof(FactionHQ), nameof(FactionHQ.AddSupplyUnit)),
                                    AccessTools.Method(typeof(PrimevaSupply), nameof(Deliver)));

    static void Deliver(FactionHQ hq, UnitDefinition unit, int count) =>
        hq.AddSupplyUnit(NextDelivery(hq, unit, ref remainder), count);

    static UnitDefinition NextDelivery(FactionHQ hq, UnitDefinition unit, ref int progress)
    {
        if (hq != primeva || varun == null || unit.jsonKey != Compass || ++progress != 3) return unit;
        progress = 0;
        return varun;
    }

    public static object? FactoryReadout()
    {
        var site = MissionManager.CurrentMission?.buildings.Find(b => b.faction == FactionHelper.Primeva && b.factoryOptions?.productionType == Compass);
        if (site == null || !UnitRegistry.TryGetUnit(site.UniqueName, out var unit) || !unit.TryGetComponent<Factory>(out var factory)
            || unit.NetworkHQ?.faction?.factionName != FactionHelper.Primeva || factory.ProductionUnit == null) return null;

        var preview = remainder;
        string Next() => NextDelivery(unit.NetworkHQ, factory.ProductionUnit, ref preview).jsonKey;
        return new { factory = site.UniqueName, deliveries = $"{Next()}|{Next()}|{Next()}" };
    }
}
