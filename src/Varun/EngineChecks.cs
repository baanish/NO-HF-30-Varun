using System;
using HarmonyLib;
using UnityEngine;

namespace Varun;

[HarmonyPatch(typeof(BootHandler), "ProcessBootTitle")]
static class EngineChecks
{
    static BootSequence? twin;

    static void Prefix(Aircraft ___aircraft, ref BootSequence ___bootSequence)
    {
        if (!TargetingPods.IsVarun(___aircraft)) return;
        if (twin == null)
        {
            twin = UnityEngine.Object.Instantiate(Resources.Load<BootSequence>("TacScreen/Boot/Sequences/Default"));
            foreach (var step in twin.sequence)
            {
                if (!step.text.TrimStart().StartsWith("ENGINE ", StringComparison.Ordinal)) continue;
                var end = step.text.IndexOf('\n');
                var row = end < 0 ? step.text : step.text.Substring(0, end).TrimEnd('\r');
                var status = row.TrimStart().Substring("ENGINE".Length).TrimStart();
                var column = row.Length - status.Length;
                step.text = "  LEFT ENGINE".PadRight(column) + status + "\n" +
                    "  RIGHT ENGINE".PadRight(column) + status + step.text.Substring(row.Length);
                break;
            }
        }
        ___bootSequence = twin;
    }
}
