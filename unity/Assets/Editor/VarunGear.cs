// VarunGear: puts the Revoker's landing gear on the Varun's legs, wheels and doors.
//
// The game applies tyre forces at the probe origin. Raising it resists tipping in a turn. Raking the main probes aft
// keeps enough weight on the nose to trip the 5% switch with heavy outer stores, without moving the tyre contact points.

using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunGear
    {
        // Both main legs write their own drag over the fuselage's when they come down, so each carries the pair's.
        const float MainDrag = 4.4f;
        const float NoseDrag = 1.1f;

        public static void Apply(GameObject root, VarunAirframe airframe)
        {
            var body = OnlyOn(root, "AeroPart");
            var cockpit = Find(root, "cockpit");
            FitLeg(root, airframe, "N", null, Find(root, "cockpit/gearHinge_F"), "gear_F", "bumpstop_F", "bumpstop_F/gear_F_unsprung", "wheel_F",
                OnlyOn(cockpit.gameObject, "AeroPart"), NoseDrag, 300000f, 100000f, 0.47f, new[] { "geardoor_FL", "geardoor_FR" }.Select(d => cockpit.Find(d)).ToArray());
            foreach (var side in new[] { "L", "R" })
            {
                var mount = Find(root, "gearMount_" + side);
                // A carrier wire's invisible box stands 0.12 m above the deck, so a wheel that lands on it is squeezed that much
                // further for a step. The limit is a 12 t landing at 7.5 m/s of sink plus that box.
                FitLeg(root, airframe, side, mount, mount.Find("gearHinge_" + side), $"gear_{side}_sprung", "bumpstop_" + side, $"gear_{side}_unsprung", "wheel_" + side,
                    body, MainDrag, 550000f, 68000f, 0.57f, new[] { "geardoor_" + side, "geardoor_" + side + side }.Select(d => Find(root, d)).ToArray());
            }

            var lamp = Find(root, "cockpit/geardoorHinge_FF/geardoor_FF/gearlight_F");
            lamp.SetParent(Find(root, "cockpit/gearHinge_F/gear_F"), true);
            lamp.SetPositionAndRotation(new Vector3(0f, -1.05f, 3.32f), Quaternion.LookRotation(new Vector3(0f, -0.087f, 0.996f), Vector3.up));
            foreach (var gone in new[] { "cockpit/geardoorHinge_FF", "cockpit/gear_F_armTarget", "wing1a_L/gear_armtarget_L", "wing1a_R/gear_armtarget_R" })
                Object.DestroyImmediate(Find(root, gone).gameObject);
            VarunSections.Purge(root, "damageMaterial.renderers");
            Debug.Log(Tag + $"gear: main probes {airframe.Legs["L"].travel:F2} m long, wheels {airframe.Legs["L"].radius:F3} m and {airframe.Legs["N"].radius:F3} m");
        }

        static void FitLeg(GameObject root, VarunAirframe airframe, string leg, Transform mount, Transform hinge, string sprungName, string bumpName, string unsprungName,
            string wheelName, Component carrier, float drag, float spring, float damping, float limit, Transform[] doors)
        {
            var measured = airframe.Legs[leg];
            Require(Mathf.Approximately(measured.travel, leg == "N" ? 0.54f : 1.30f), $"Gear {leg} requires the long-stroke airframe export");
            // The Revoker's right leg is its left one with a negative scale.
            foreach (var part in hinge.GetComponentsInChildren<Transform>(true).Concat(new[] { mount }).Where(t => t != null))
                if (part.name != "chocks")
                    part.localScale = Vector3.one;
            if (mount != null)
                airframe.Place(mount, "Gear_" + leg);
            airframe.Place(hinge, "Gear_" + leg);
            // The game breaks a leg whose hinge rests at a local x angle outside 0 to 10 degrees.
            Require(Quaternion.Angle(hinge.localRotation, Quaternion.identity) < 0.01f, $"{hinge.name} does not rest at zero");
            hinge.localRotation = Quaternion.identity;

            var sprung = hinge.Find(sprungName);
            airframe.Place(sprung, "Strut_" + leg);
            var bump = sprung.Find(bumpName);
            airframe.Place(bump, "Bump_" + leg);
            var unsprung = sprung.Find(unsprungName);
            airframe.Place(unsprung, "Slider_" + leg);
            unsprung.localRotation = Quaternion.identity;
            var wheel = unsprung.Find(wheelName);
            airframe.Place(wheel, "Wheel_" + leg);
            var cast = leg == "N" ? new GameObject("castPoint_F").transform : bump.Find("castPoint_" + leg);
            cast.SetParent(bump, false);
            airframe.Place(cast, "Cast_" + leg);
            if (leg != "N")
            {
                var contact = cast.position - cast.up * measured.travel;
                cast.up = new Vector3(0f, measured.travel, -0.11f).normalized;
                cast.position = contact + cast.up * measured.travel;
                airframe.Place(unsprung.Find("axle_" + leg), "Wheel_" + leg);
            }
            var chocks = unsprung.Find("chocks");
            var stock = chocks.localScale;
            var size = measured.radius / (leg == "N" ? 0.254f : 0.42f);
            chocks.localScale = new Vector3(Mathf.Abs(stock.x), stock.y, stock.z) * size;
            chocks.SetPositionAndRotation(wheel.position + Vector3.down * (measured.radius + 0.01f), Quaternion.identity);
            Object.DestroyImmediate(sprung.Find(leg == "N" ? "gear_F_arm" : $"gear_{leg}_arm").gameObject);

            airframe.SetMesh(sprung, "varun_Gear_" + leg);
            airframe.SetMesh(unsprung, "varun_Slider_" + leg);
            airframe.SetMesh(wheel, "varun_Wheel_" + leg);
            var box = sprung.GetComponent<BoxCollider>();
            box.center = new Vector3(measured.boxCentre[0], measured.boxCentre[1], measured.boxCentre[2]);
            box.size = new Vector3(measured.boxSize[0], measured.boxSize[1], measured.boxSize[2]);

            var rigs = new[] { "Door_" + leg, "Cover_" + leg };
            for (var i = 0; i < doors.Length; i++)
            {
                var pivot = new GameObject("doorMount_" + rigs[i]).transform;
                pivot.SetParent(carrier.transform, false);
                airframe.Place(pivot, rigs[i]);
                doors[i].SetParent(pivot, false);
                doors[i].localPosition = Vector3.zero;
                doors[i].localRotation = Quaternion.identity;
                airframe.SetMesh(doors[i], "varun_" + rigs[i]);
            }

            Edit(OnlyOn(sprung.gameObject, "LandingGear"), so =>
            {
                Property(so, "attachedPart").objectReferenceValue = carrier;
                Property(so, "extendedDrag").floatValue = drag;
                Property(so, "suspensionTravel").floatValue = measured.travel;
                Property(so, "springRate").floatValue = spring;
                Property(so, "dampingRate").floatValue = damping;
                Property(so, "castPoint").objectReferenceValue = cast;
                Property(so, "wheelRadius").floatValue = measured.radius;
                Property(so, "maxCompression").floatValue = limit;
                Property(so, "frictionCoef").floatValue = 0.8f;
                Property(so, "foldDegrees").floatValue = measured.fold;
                if (leg == "N")
                    Property(so, "foldSpeed").floatValue = Mathf.Abs(measured.fold) / 3f;
                Property(so, "strutRotation").floatValue = 0f;
                Property(so, "hingeBaseAngles").vector3Value = Vector3.zero;
                Property(so, "movingParts").arraySize = 0;
                var list = Property(so, "gearDoors");
                list.arraySize = doors.Length;
                for (var i = 0; i < doors.Length; i++)
                {
                    var door = list.GetArrayElementAtIndex(i);
                    door.FindPropertyRelative("transform").objectReferenceValue = doors[i];
                    door.FindPropertyRelative("closedAngle").vector3Value = Vector3.zero;
                    door.FindPropertyRelative("openAngle").vector3Value = new Vector3(0f, 0f, -airframe.Angle(rigs[i]));
                }
            });
        }
    }
}
