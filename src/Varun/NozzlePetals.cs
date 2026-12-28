using HarmonyLib;
using UnityEngine;

namespace Varun;

/// <summary>
/// Opens and shuts one engine's nozzle petals with its thrust, and plays the ignition sound once as its afterburner lights.
/// The game has no moving nozzles, so this runs per frame, only on Varun engines: it reads the engine's thrust, and writes
/// the mesh only when the opening has changed and a camera sees the petals. The mesh's open shape is 0 at full dry power, 100 fully open.
/// </summary>
public sealed class NozzlePetals : MonoBehaviour
{
    const float IdleOpening = 44f;
    const float OpeningPerSecond = 70f;
    const float FlameRoot = 0.814f;
    const float GlowEnd = 0.659f;
    const float FlameRadius = 0.524f;

    JetNozzle nozzle = null!;
    SkinnedMeshRenderer petals = null!;
    Transform glow = null!;
    AudioSource? ignition;
    float reheatThrust;
    bool reheat;
    float shown = IdleOpening;
    float settledDry = -1f;
    float settledBurner;

    public float Opening { get; private set; } = IdleOpening;

    void Update()
    {
        var thrust = nozzle.GetTotalThrust();
        if (thrust == settledBurner && nozzle.thrustRatio == settledDry) return;
        var burning = reheatThrust > 0f ? Mathf.Clamp01(thrust / reheatThrust) : 0f;
        if (burning > 0.05f != reheat)
        {
            reheat = !reheat;
            if (reheat && ignition != null) ignition.Play();
        }
        var target = reheat ? 100f * burning : IdleOpening * (1f - nozzle.thrustRatio);
        if (Mathf.Abs(target - Opening) > 0.5f)
        {
            settledDry = -1f;
            Opening = Mathf.MoveTowards(Opening, target, OpeningPerSecond * Time.deltaTime);
        }
        else if (Mathf.Abs(Opening - shown) < 0.5f)
        {
            settledDry = nozzle.thrustRatio;
            settledBurner = thrust;
            return;
        }
        if (Mathf.Abs(Opening - shown) < 0.5f || !petals.isVisible) return;
        ShowOpening();
    }

    void ShowOpening()
    {
        shown = Opening;
        petals.SetBlendShapeWeight(0, shown);
        var open = shown * 0.01f;
        var radius = Mathf.Lerp(0.310f, 0.388f, open);
        var lip = Mathf.Lerp(0.431f, 0.446f, open);
        var width = radius / FlameRadius;
        glow.localScale = new Vector3(width, width, lip / GlowEnd) / nozzle.transform.localScale.x;
    }

    [HarmonyPatch(typeof(JetNozzle), "Awake")]
    static class AddToVarunNozzles
    {
        static void Postfix(JetNozzle __instance)
        {
            var engine = __instance.transform.parent;
            var petals = engine != null ? engine.Find("varun_Petals_" + engine.name[engine.name.Length - 1]) : null;
            if (petals == null) return;
            var driver = petals.gameObject.AddComponent<NozzlePetals>();
            driver.nozzle = __instance;
            driver.petals = petals.GetComponent<SkinnedMeshRenderer>();
            driver.glow = __instance.transform.Find("afterburner_nozzle_glow");
            var flame = __instance.transform.Find("afterburner_flame");
            flame.SetParent(driver.glow, false);
            flame.localPosition = Vector3.forward * (FlameRoot - GlowEnd);
            driver.ShowOpening();
            driver.reheatThrust = __instance.GetMaxThrust();
            var sound = __instance.transform.Find("reheat_ignition");
            driver.ignition = sound != null ? sound.GetComponent<AudioSource>() : null;
            // The game mutes a jet's registered sounds while it flies toward the camera faster than sound.
            if (driver.ignition != null) engine!.GetComponent<UnitPart>().parentUnit.RegisterDopplerSound(driver.ignition);
        }
    }
}
