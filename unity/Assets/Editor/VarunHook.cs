// VarunHook: the Varun's arrestor hook, a mount for the Tail Hook station built from copies of the stock Compass's.
//
// The game's own TailHook does the work: it lowers the hook by itself below 100 m/s, descending between 30 and 120 m, raises
// it above 100 m/s, and catches a wire that the line from hinge to point crosses. The landing autopilot only picks a deck
// with wires when the fitted mount is flagged tailHook, so every standard loadout carries it.

using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunHook
    {
        public const string Key = "baanish_varun_tail_hook";
        const string Stock = "Assets/Blueprinter/_donotship/";
        const float Length = 2.34f; // hinge to point, airframe/proxies.py

        public static Object WriteMount(VarunAirframe airframe)
        {
            var prefabPath = VarunBuild.Folder + "/" + Key + ".prefab";
            var mountPath = VarunBuild.Folder + "/" + Key + ".asset";
            Require(AssetDatabase.CopyAsset(Stock + "GameObject/TailHook_Trainer_PLACEHOLDER.prefab", prefabPath)
                && AssetDatabase.CopyAsset(Stock + "MonoBehaviour/TailHook_Trainer_PLACEHOLDER.asset", mountPath), "could not copy the Compass's tail hook");
            var down = airframe.Angle("Hook");
            EditPrefab(prefabPath, root =>
            {
                root.name = Key;
                airframe.Place(root.transform, "Hook");
                var hinge = Find(root, "hinge");
                var arm = hinge.Find("hook");
                var end = arm.Find("hookEnd");
                foreach (var joint in new[] { hinge, arm })
                    joint.SetLocalPositionAndRotation(Vector3.zero, Quaternion.identity);
                airframe.SetMesh(arm, "varun_Hook");
                end.localPosition = new Vector3(0f, 0f, -Length);
                Edit(OnlyOn(root, "TailHook"), so =>
                {
                    // The airframe's own weight and drag already include the hook.
                    Property(so, "mass").floatValue = 0f;
                    Property(so, "stowedAngle").floatValue = 0f;
                    Property(so, "deployedAngle").floatValue = -down;
                });
                root.transform.SetLocalPositionAndRotation(Vector3.zero, Quaternion.identity);
            });
            var mount = AssetDatabase.LoadMainAssetAtPath(mountPath);
            mount.name = Key;
            Edit(mount, so =>
            {
                Property(so, "jsonKey").stringValue = Key;
                Property(so, "prefab").objectReferenceValue = AssetDatabase.LoadAssetAtPath<GameObject>(prefabPath);
                foreach (var field in new[] { "mass", "emptyMass", "drag", "emptyDrag" })
                    Property(so, field).floatValue = 0f;
                Require(Property(so, "tailHook").boolValue, "the Compass's hook mount is no longer flagged tailHook");
            });
            EditorUtility.SetDirty(mount);
            AssetDatabase.SaveAssets();
            Debug.Log(Tag + $"tail hook: {Length} m, swings down {down} degrees");
            return mount;
        }
    }
}
