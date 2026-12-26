using System;
using HarmonyLib;
using UnityEngine;

namespace Varun;

[HarmonyPatch(typeof(Pilot), "Pilot_OnInitialize")]
static class SeatedPilot
{
    static void Postfix(Pilot __instance, SkinnedMeshRenderer ___skinnedMeshRenderer)
    {
        if (!TargetingPods.IsVarun(__instance.aircraft) || ___skinnedMeshRenderer == null) return;
        var bones = ___skinnedMeshRenderer.bones;

        void Grip(string side, Vector3 shoulder, Vector3 elbow, Vector3 wrist)
        {
            int Index(string joint) => Array.FindIndex(bones, bone => bone != null && bone.name == joint + side);
            var arm = Index("upperarm_");
            var forearm = Index("forearm_");
            var hand = Index("hand_");
            if (arm < 0 || forearm < 0 || hand < 0) return;

            Transform Pose(int index, Transform parent, Vector3 rotation)
            {
                var joint = new GameObject("varun_" + bones[index].name).transform;
                joint.SetParent(parent, false);
                joint.localPosition = bones[index].localPosition;
                joint.localEulerAngles = rotation;
                return bones[index] = joint;
            }

            var upper = Pose(arm, bones[arm].parent, shoulder);
            var lower = Pose(forearm, upper, elbow);
            Pose(hand, lower, wrist);
        }

        Grip("L", new(18.7f, -5.5f, 138.2f), new(81.8f, -2f, -4.6f), new(-2.5f, -46f, 5.8f));
        Grip("R", new(8.3f, -3.8f, -138.8f), new(37.3f, -59.5f, -36.2f), new(13.3f, -2.1f, -35f));
        ___skinnedMeshRenderer.bones = bones;
    }
}
