// VarunIntake: what hangs under the intakes. The left one carries a fixed targeting pod, whose window holds the jet's one laser.
// The right one is a weapon station that takes a twin-barrel gun or a second targeting pod.
//
// The game keeps one LaserDesignator an aircraft and reads how many targets it lights from it, so the second pod brings no
// laser of its own: TargetingPods in the plugin raises that number, and the jet's spotting range, while the pod is fitted.

using System;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunIntake
    {
        public const string Gun = "baanish_varun_gun";
        public const string Pod = "baanish_varun_targeting_pod";
        public const string Station = "Station_Intake_R";
        const string Stock = "Assets/Blueprinter/_donotship/";

        // The gun's balance. Everything but the rounds is the stock 20 mm gun pod's, which carries 250.
        const int Rounds = 220;
        const float RoundsPerMinute = 1500f;
        const float Spread = 2f;
        const float MuzzleVelocity = 1100f;
        const float PierceDamage = 400f;
        const float BlastDamage = 0.015f;
        const float RoundMass = 0.27f;
        const float GunMass = 100f;

        const float PodMass = 200f;

        // How far the jet's own eyes see, as a share of each target's visible range, up to VisualRange metres. Both are the Revoker's.
        const float Magnification = 0.7f;
        const float VisualRange = 10000f;
        const int LaserTargets = 1;
        const float LaserRange = 15000f;

        public static void WriteMounts(VarunAirframe airframe)
        {
            WriteGun(airframe);
            WritePod(airframe);
            AssetDatabase.SaveAssets();
            Debug.Log(Tag + $"right intake: gun with {Rounds} rounds, or a {PodMass} kg targeting pod");
        }

        static void WriteGun(VarunAirframe airframe)
        {
            var (prefab, mount) = CopyGunPod(Gun);
            Object info = null;
            Edit(mount, so => info = Property(so, "info").objectReferenceValue);
            var infoPath = VarunBuild.Folder + "/" + Gun + "_info.asset";
            Require(info != null && AssetDatabase.CopyAsset(AssetDatabase.GetAssetPath(info), infoPath), "could not copy the 20 mm gun pod's weapon data");
            info = AssetDatabase.LoadMainAssetAtPath(infoPath);
            info.name = Gun + "_info";
            Edit(info, so =>
            {
                Property(so, "weaponName").stringValue = "20mm Twin Cannon";
                Property(so, "shortName").stringValue = "GUN 20MM";
                Property(so, "description").stringValue = "Twin-barrel 20mm cannon tucked under the right intake.";
                Property(so, "muzzleVelocity").floatValue = MuzzleVelocity;
                Property(so, "pierceDamage").floatValue = PierceDamage;
                Property(so, "blastDamage").floatValue = BlastDamage;
                Property(so, "massPerRound").floatValue = RoundMass;
            });
            EditPrefab(prefab, root =>
            {
                root.name = Gun;
                airframe.Place(root.transform, Station);
                var gun = OnlyBelow(root, "Gun");
                var renderer = airframe.SetMesh(gun.transform, "varun_Gun_R");
                airframe.Place(root.GetComponentsInChildren<Transform>(true).Single(t => t.name == "muzzle"), "Muzzle_R");
                Edit(gun, so =>
                {
                    Property(so, "info").objectReferenceValue = info;
                    Property(so, "ammo").intValue = Rounds;
                    Property(so, "magazineCapacity").intValue = Rounds;
                    Property(so, "fireRate").floatValue = RoundsPerMinute;
                    VarunAudio.ApplyGun(so);
                    Property(so, "bulletSpread").floatValue = Spread;
                });
                Finish(root, renderer);
            });
            WriteMount(mount, Gun, prefab, info, "20mm Twin Cannon", "", Rounds, GunMass, GunMass + Rounds * RoundMass);
        }

        static void WritePod(VarunAirframe airframe)
        {
            var (prefab, mount) = CopyGunPod(Pod);
            EditPrefab(prefab, root =>
            {
                root.name = Pod;
                airframe.Place(root.transform, Station);
                foreach (var child in root.transform.Cast<Transform>().ToList())
                    Object.DestroyImmediate(child.gameObject);
                var body = airframe.AddMesh(root.transform, "varun_Pod_R");
                Finish(root, body, airframe.AddMesh(root.transform, "varun_PodHead_R"));
            });
            WriteMount(mount, Pod, prefab, null, "Second Targeting Pod", "A second laser, so two targets can be lit at once, and 25% more optical range.", 0, PodMass, PodMass);
        }

        static (string Prefab, Object Mount) CopyGunPod(string key)
        {
            var prefab = VarunBuild.Folder + "/" + key + ".prefab";
            var mount = VarunBuild.Folder + "/" + key + ".asset";
            Require(AssetDatabase.CopyAsset(Stock + "GameObject/gun_20mm_pod_PLACEHOLDER.prefab", prefab)
                && AssetDatabase.CopyAsset(Stock + "MonoBehaviour/gun_20mm_pod_PLACEHOLDER.asset", mount), "could not copy the 20 mm gun pod");
            return (prefab, AssetDatabase.LoadMainAssetAtPath(mount));
        }

        // The livery goes on a skinnable renderer's first material, and the collider shrinks to what shows.
        static void Finish(GameObject root, MeshRenderer renderer, MeshRenderer head = null)
        {
            Edit(OnlyOn(root, "ColorableMount"), so =>
            {
                SetReferences(Property(so, "colorableRenderers"));
                SetReferences(Property(so, "skinnableRenderers"), renderer);
            });
            var shown = renderer.GetComponent<MeshFilter>().sharedMesh.bounds;
            if (head != null)
            {
                var bounds = head.GetComponent<MeshFilter>().sharedMesh.bounds;
                bounds.center += head.transform.localPosition;
                shown.Encapsulate(bounds);
            }
            var collider = root.GetComponent<CapsuleCollider>();
            Require(collider != null, "the 20 mm gun pod has no capsule collider");
            collider.direction = 2;
            collider.center = shown.center;
            collider.radius = Mathf.Min(shown.extents.x, shown.extents.y);
            collider.height = shown.size.z;
            root.transform.position = Vector3.zero;
        }

        static void WriteMount(Object mount, string key, string prefab, Object info, string name, string description, int ammo, float emptyMass, float mass)
        {
            mount.name = key;
            Edit(mount, so =>
            {
                Property(so, "jsonKey").stringValue = key;
                Property(so, "prefab").objectReferenceValue = AssetDatabase.LoadAssetAtPath<GameObject>(prefab);
                Property(so, "info").objectReferenceValue = info;
                Property(so, "mountName").stringValue = name;
                Property(so, "description").stringValue = description;
                Property(so, "ammo").intValue = ammo;
                Property(so, "emptyMass").floatValue = emptyMass;
                Property(so, "mass").floatValue = mass;
            });
            EditorUtility.SetDirty(mount);
        }

        // The Revoker's laser sits in its nose. The Varun's looks out of the left pod and goes with the section that carries it.
        public static void FitSensors(GameObject root, VarunAirframe airframe)
        {
            Edit(OnlyBelow(root, "Radar"), so =>
            {
                Property(so, "RadarParameters.maxRange").floatValue = 26250f;
                Property(so, "RadarParameters.minSignal").floatValue = 0.7f;
                Property(so, "RadarParameters.clutterFactor").floatValue = 0.15f;
            });
            var stock = OnlyBelow(root, "LaserDesignator");
            var cheek = VarunSections.Part(root, "Cheek_L");
            VarunSections.AddToDetailLevel(root, 0, airframe.AddMesh(cheek.transform, "varun_PodHead_L"));
            var window = new GameObject("laser_L").transform;
            window.SetParent(cheek.transform, false);
            airframe.Place(window, "Laser_L");
            var laser = CopyComponent(stock, window.gameObject);
            Object.DestroyImmediate(stock);
            Edit(laser, so =>
            {
                Property(so, "unitPart").objectReferenceValue = cheek;
                Property(so, "maxTargets").intValue = LaserTargets;
                Property(so, "range").floatValue = LaserRange;
            });
            Edit(OnlyOn(root, "Aircraft"), so =>
            {
                var eyes = Property(so, "EOTS").objectReferenceValue;
                Require(eyes != null, "the Revoker has no visual detector");
                Edit(eyes, detector =>
                {
                    Property(detector, "visualRange").floatValue = VisualRange;
                    Property(detector, "magnification").floatValue = Magnification;
                });
            });
        }
    }
}
