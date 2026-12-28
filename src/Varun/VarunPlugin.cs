using System.Collections.Generic;
using System.Linq;
using BepInEx;
using HarmonyLib;
using UnityEngine;

namespace Varun;

/// <summary>
/// The HF-30 Varun plugin. The aircraft itself is the Blueprinter bundle beside it. This moves its nozzle petals
/// (<see cref="NozzlePetals"/>), identifies the mod in the log and answers scenario checks.
/// </summary>
[BepInPlugin(Guid, "HF-30 Varun", "0.1.1")]
[BepInDependency("com.nikkorap.blueprinter", BepInDependency.DependencyFlags.SoftDependency)]
[BepInDependency(Armory.Guid, BepInDependency.DependencyFlags.SoftDependency)]
public sealed class VarunPlugin : BaseUnityPlugin
{
    public const string Guid = "baanish.varun";
    public const string AircraftKey = "baanish_varun";

    static readonly AccessTools.FieldRef<Turbojet, bool> Operable = AccessTools.FieldRefAccess<Turbojet, bool>("operable");
    static readonly AccessTools.FieldRef<Turbojet, bool> HasFuel = AccessTools.FieldRefAccess<Turbojet, bool>("hasFuel");
    static readonly AccessTools.FieldRef<Turbojet, float> MinDensity = AccessTools.FieldRefAccess<Turbojet, float>("minDensity");
    static readonly AccessTools.FieldRef<Turbojet, JetNozzle[]> Nozzles = AccessTools.FieldRefAccess<Turbojet, JetNozzle[]>("nozzles");
    static readonly AccessTools.FieldRef<Turbojet, float> FuelMin = AccessTools.FieldRefAccess<Turbojet, float>("fuelConsumptionMin");
    static readonly AccessTools.FieldRef<Turbojet, float> FuelMax = AccessTools.FieldRefAccess<Turbojet, float>("fuelConsumptionMax");
    static readonly AccessTools.FieldRef<Turbojet, string> FailureMessage = AccessTools.FieldRefAccess<Turbojet, string>("failureMessage");
    static readonly AccessTools.FieldRef<EngineTelemetry, string> PanelEngine = AccessTools.FieldRefAccess<EngineTelemetry, string>("engineName");
    static readonly AccessTools.FieldRef<EngineTelemetry, TMPro.TextMeshProUGUI> PanelStatus = AccessTools.FieldRefAccess<EngineTelemetry, TMPro.TextMeshProUGUI>("statusDisplay");
    static readonly AccessTools.FieldRef<StatusDisplay, List<GameObject>> FireLights = AccessTools.FieldRefAccess<StatusDisplay, List<GameObject>>("failureIndicators");
    static readonly AccessTools.FieldRef<StatusDisplay, AudioSource> AlertVoice = AccessTools.FieldRefAccess<StatusDisplay, AudioSource>("damageAlertSource");

    static readonly AccessTools.FieldRef<Airbrake, float> AirbrakeOpen = AccessTools.FieldRefAccess<Airbrake, float>("openAmount");

    void Awake()
    {
        PrimevaSupply.Install(Config);
        VarunMissions.Install(Config);
        var harmony = new Harmony(Guid);
        harmony.PatchAll(typeof(VarunPlugin).Assembly);
        var ops = AccessTools.Method("Blueprinter.PatchRunner:ApplyAllOps");
        if (ops != null)
        {
            harmony.Patch(ops, postfix: new HarmonyMethod(typeof(VarunMounts), nameof(VarunMounts.AddMounts)));
            Armory.Install(harmony, ops);
        }
        Logger.LogInfo($"HF-30 Varun {Info.Metadata.Version} ({Guid})");
    }

    /// <summary>
    /// For scenario checks, on whatever aircraft the player flies, so the stock Revoker is read the same way: each turbojet
    /// by the part it sits on, the fuel and mass on board, the cockpit's engine panels, and the damage display's fire lights
    /// and last voice line.
    /// </summary>
    public object? AgenticState()
    {
        if (!GameManager.GetLocalAircraft(out var aircraft)) return PrimevaSupply.FactoryReadout();
        var jets = aircraft.engineStates.OfType<Turbojet>().Where(jet => jet != null).ToArray();
        var report = SceneSingleton<AircraftActionsReport>.i;
        var messages = report != null ? report.CurrentText.ToString() : "";
        var damage = FindAnyObjectByType<StatusDisplay>();
        var voice = damage != null ? AlertVoice(damage) : null;
        var airbrake = aircraft.GetComponent<Airbrake>();
        return new
        {
            fuel_kg = aircraft.GetFuelQuantity(),
            price_millions = aircraft.definition.value,
            radar_range_m = aircraft.radar != null ? aircraft.radar.GetRadarRange() : 0f,
            parts_mass_kg = aircraft.partLookup.Where(part => part != null && !part.IsDetached()).Sum(part => part.mass),
            thrust_n = jets.Sum(jet => jet.GetThrust()),
            fuel_flow = jets.Sum(jet => FuelFlow(aircraft, jet)),
            engines = jets.ToDictionary(jet => jet.name, jet => new
            {
                thrust_n = jet.GetThrust(),
                afterburner_n = Nozzles(jet).Sum(nozzle => nozzle.GetTotalThrust()),
                rpm_frac = jet.GetRPMRatio(),
                fuel_flow = FuelFlow(aircraft, jet),
                operable = Operable(jet),
                hit_points = jet.GetComponent<UnitPart>().hitPoints,
                failure_shown = messages.Contains(FailureMessage(jet)),
            }),
            panels = FindObjectsByType<EngineTelemetry>(FindObjectsSortMode.None).Where(panel => PanelEngine(panel) != null).ToDictionary(panel => PanelEngine(panel), panel => new
            {
                status = PanelStatus(panel).text,
                text = string.Join("|", panel.GetComponentsInChildren<TMPro.TextMeshProUGUI>().Select(text => text.text)),
            }),
            fire_lights = damage != null ? string.Join("|", FireLights(damage).Where(light => light.activeSelf).Select(light => light.name)) : "",
            petals = OnParts<NozzlePetals>(aircraft).ToDictionary(petals => petals.name, petals => petals.Opening),
            airbrake_open = airbrake != null ? AirbrakeOpen(airbrake) : 0f,
            pylons = string.Join("|", OnParts<MeshRenderer>(aircraft).Where(IsShownPylon).Select(pylon => pylon.name)),
            armament = Armament(aircraft),
            voice = voice != null && voice.clip != null ? voice.clip.name : "",
            jets = FindObjectsByType<Aircraft>(FindObjectsSortMode.None).Where(jet => jet.partLookup.Count > 0 && jet.UniqueName != null).GroupBy(jet => jet.UniqueName).ToDictionary(jets => jets.Key, jets => Sections(jets.First())),
        };
    }

    static object Armament(Aircraft aircraft)
    {
        var laser = aircraft.GetLaserDesignator();
        var eyes = aircraft.EOTS;
        return new
        {
            mounts = string.Join("|", aircraft.weaponManager.hardpointSets.Select(set => set.mount.WeaponMount != null ? set.mount.WeaponMount.jsonKey : "")),
            laser_targets = laser != null ? laser.GetMaxTargets() : 0,
            lased = laser != null ? string.Join("|", laser.GetLasedTargets().Where(unit => unit != null).Select(unit => unit.UniqueName).OrderBy(name => name)) : "",
            lased_count = laser != null ? laser.LasedTargetCount() : 0,
            visual_range_m = eyes != null ? eyes.GetVisualRange() : 0f,
            magnification = eyes != null ? eyes.GetVisualMagnification() : 0f,
            seen = eyes != null ? eyes.detectedTargets.Where(unit => unit != null && unit.UniqueName != null).GroupBy(unit => unit.UniqueName)
                .ToDictionary(same => same.Key, same => Vector3.Distance(same.First().transform.position, eyes.GetScanPoint().position)) : null,
        };
    }

    static object Sections(Aircraft aircraft)
    {
        var parts = aircraft.partLookup.Where(part => part != null).ToArray();
        return new
        {
            simple_physics = aircraft.cockpit is AeroPart cockpit && cockpit.HasSimplePhysics(),
            lost = string.Join("|", parts.Where(part => part.IsDetached()).Select(part => part.name).OrderBy(name => name)),
            hit_points = parts.GroupBy(part => part.name).ToDictionary(same => same.Key, same => same.First().hitPoints),
            gear = OnParts<GearCovers>(aircraft).ToDictionary(leg => leg.name, leg => new { cover_open = leg.CoverOpening, leg_fold_deg = leg.LegFold }),
            fuel_kg = parts.Select(part => part.GetComponent<FuelTank>()).Where(tank => tank != null).ToDictionary(tank => tank.name, tank => tank.fuelMass),
        };
    }

    // The game unparents the wings, engines and other sections of a jet flown up close (AeroPart), so the root doesn't hold them.
    static IEnumerable<T> OnParts<T>(Aircraft aircraft) where T : Component =>
        aircraft.partLookup.Where(part => part != null).SelectMany(part => part.GetComponentsInChildren<T>()).Distinct();

    static bool IsShownPylon(MeshRenderer renderer) =>
        renderer.enabled && (renderer.name.StartsWith("varun_Pylon_") || renderer.name == "varun_Centreline");

    // What Turbojet.FixedUpdate passes to Aircraft.UseFuel once a second.
    static float FuelFlow(Aircraft aircraft, Turbojet jet) =>
        (aircraft.Ignition && Operable(jet) && aircraft.airDensity > MinDensity(jet) && HasFuel(jet) ? Mathf.Lerp(FuelMin(jet), FuelMax(jet), jet.GetSpoolPercentage()) : 0f) + Nozzles(jet).Sum(nozzle => nozzle.GetFuelConsumption());
}
