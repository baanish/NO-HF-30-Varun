using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace Varun;

[HarmonyPatch(typeof(Canopy), nameof(Canopy.Eject))]
static class CanopyRelease
{
    static void Prefix(Canopy __instance, Renderer[] ___glassRenderers)
    {
        if (__instance.ejectionTransform == null || ___glassRenderers == null) return;
        foreach (var pane in ___glassRenderers)
            if (pane != null && pane.name == "varun_Release_glass_inside")
                pane.transform.parent.SetParent(__instance.ejectionTransform, true);
    }
}

/// <summary>
/// Gives the Varun's cracking glass the Revoker's crack and roughness textures. Blueprinter can point a bundle's material at a
/// stock shader but not at stock textures inside a changed material, so they are copied once, as the player's first Varun starts.
/// </summary>
[HarmonyPatch(typeof(Canopy), "Canopy_OnInitialize")]
static class GlassCracks
{
    const string VarunGlass = "varun_CrackingGlass";
    const string RevokerGlass = "fighter1_glass_int";
    static readonly string[] Textures =
        { "_SampleTexture2D_51ab9e981153496b807052eb4be84d33_Texture_1_Texture2D", "_Transmission_Roughness", "_Transmission_Strength" };
    static readonly AccessTools.FieldRef<Canopy, Renderer[]> GlassRenderers = AccessTools.FieldRefAccess<Canopy, Renderer[]>("glassRenderers");

    static void Postfix(Canopy __instance)
    {
        var panes = GlassRenderers(__instance);
        var glass = panes.Where(pane => pane != null).Select(pane => pane.sharedMaterial).FirstOrDefault(material => material != null && material.name == VarunGlass);
        if (glass == null) return;
        foreach (var pane in panes)
            if (pane != null && pane.sharedMaterial == glass)
                pane.gameObject.layer = PhysicsLayers.Cockpit;
        if (Textures.All(texture => glass.GetTexture(texture) != null)) return;
        var stock = Resources.FindObjectsOfTypeAll<Material>().FirstOrDefault(material => material.name == RevokerGlass);
        if (stock == null)
        {
            Debug.LogError($"HF-30 Varun: no {RevokerGlass} material in the game, so the canopy won't show cracks");
            return;
        }
        foreach (var texture in Textures) glass.SetTexture(texture, stock.GetTexture(texture));
    }
}
