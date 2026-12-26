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

    JetNozzle nozzle = null!;
    SkinnedMeshRenderer petals = null!;
    AudioSource? ignition;
    float reheatThrust;
    bool reheat;
    float shown = IdleOpening;

    public float Opening { get; private set; } = IdleOpening;

    void Update()
    {
        var burning = nozzle.GetTotalThrust() / reheatThrust;
        if (burning > 0.05f != reheat)
        {
            reheat = !reheat;
            if (reheat && ignition != null) ignition.Play();
        }
        var target = reheat ? 100f * burning : IdleOpening * (1f - nozzle.thrustRatio);
        if (Mathf.Abs(target - Opening) > 0.5f) Opening = Mathf.MoveTowards(Opening, target, OpeningPerSecond * Time.deltaTime);
        if (Mathf.Abs(Opening - shown) < 0.5f || !petals.isVisible) return;
        shown = Opening;
        petals.SetBlendShapeWeight(0, shown);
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
            driver.petals.SetBlendShapeWeight(0, IdleOpening);
            driver.reheatThrust = __instance.GetMaxThrust();
            var sound = __instance.transform.Find("reheat_ignition");
            driver.ignition = sound != null ? sound.GetComponent<AudioSource>() : null;
            // The game mutes a jet's registered sounds while it flies toward the camera faster than sound.
            if (driver.ignition != null) engine!.GetComponent<UnitPart>().parentUnit.RegisterDopplerSound(driver.ignition);
        }
    }
}
