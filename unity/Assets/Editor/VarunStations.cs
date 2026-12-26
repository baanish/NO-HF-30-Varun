// VarunStations: the Varun's weapon stations, what each may carry, and its loadouts.
//
// The game saves a loadout by station order, so the order here must never change.

using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunStations
    {
        const string None = "";
        const string Tank = "baanish_varun_conformal_tank";
        const int TankFuel = 1000;
        const float TankMass = 100f;
        static readonly string[] Wing =
        {
            None, "gunpod_20mm", "AAM1_single", "AAM2_single", "AGM1_triple", "AGM_heavy_single", "AGM_heavyx2", "AShM2_single",
            "Rocket2_4Pod", "bomb_250_single", "bomb_500_single", "bomb_250_glide_single", "bomb_glide1_double_line",
        };

        // Slot is the station's place in the cockpit weapon diagram (VarunDisplays): 0 to 6 from the jet's right wing tip to its left, 7 under the right intake.
        static readonly (string Name, (string Node, string Section, int Slot)[] Points, string[] Options)[] Stations =
        {
            ("Centreline", new[] { ("Centreline", "Fuselage", 3) }, new[] { None, "gunpod_20mm", "AAM2_single", "AAM2_double", "bomb_250_single", "bomb_500_single",
                "nuclearBomb1_external", "nuclearBomb1_strategic_external", "Rocket2_4Podx3", "bomb_250_glide_single", "bomb_glide1_double_line" }),
            ("Inner Wing Pylons", new[] { ("Pylon_L1", "WingInner_L", 4), ("Pylon_R1", "WingInner_R", 2) }, Wing),
            ("Middle Wing Pylons", new[] { ("Pylon_L2", "WingOuter_L", 5), ("Pylon_R2", "WingOuter_R", 1) }, Wing),
            ("Wingtip Rails", new[] { ("Pylon_L3", "WingOuter_L", 6), ("Pylon_R3", "WingOuter_R", 0) }, new[] { None, "AAM3_single", "AAM1_single", "AAM2_single" }),
            ("Tail Hook", new[] { ("Hook", "Tail", -1) }, new[] { None, VarunHook.Key }),
            ("Right Intake", new[] { (VarunIntake.Station, "Cheek_R", 7) }, new[] { None, VarunIntake.Gun, VarunIntake.Pod }),
            ("Conformal Tanks", new[] { ("FuelTank", "Fuselage", -1) }, new[] { None, Tank }),
        };

        // One mount for each station above.
        static readonly (string Name, string[] Mounts)[] Loadouts =
        {
            ("Naval strike", new[] { None, "AGM_heavyx2", "AGM1_triple", "AAM3_single", VarunHook.Key, VarunIntake.Pod, None }),
            ("Deck patrol", new[] { "AAM2_single", "AAM2_single", "AAM2_single", "AAM3_single", VarunHook.Key, VarunIntake.Gun, None }),
            ("Anti-ship", new[] { None, "AShM2_single", "AAM2_single", "AAM1_single", VarunHook.Key, VarunIntake.Gun, None }),
            ("Bomber", new[] { "bomb_250_single", "bomb_500_single", "bomb_250_single", "AAM1_single", VarunHook.Key, None, None }),
            // The second pod takes the gun's place, so the gun pod goes on the centreline.
            ("Ground strike", new[] { "gunpod_20mm", "Rocket2_4Pod", "Rocket2_4Pod", "AAM3_single", VarunHook.Key, VarunIntake.Pod, None }),
        };

        public static void WriteTank()
        {
            var path = VarunBuild.Folder + "/" + Tank;
            var mount = ScriptableObject.CreateInstance("WeaponMount");
            Require(mount != null, "could not create the conformal tank mount");
            var empty = new GameObject(Tank);
            var prefab = PrefabUtility.SaveAsPrefabAsset(empty, path + ".prefab");
            Object.DestroyImmediate(empty);
            Require(prefab != null, "could not save the conformal tank mount");
            mount.name = Tank;
            Edit(mount, so =>
            {
                Property(so, "jsonKey").stringValue = Tank;
                Property(so, "prefab").objectReferenceValue = prefab;
                Property(so, "mountName").stringValue = "Conformal Fuel Tank";
                Property(so, "description").stringValue = $"Adds {TankFuel} kg of fuel at full load. Burns first. Cannot be jettisoned.";
                Property(so, "mass").floatValue = TankMass + TankFuel;
                Property(so, "emptyMass").floatValue = TankMass;
                Property(so, "drag").floatValue = Property(so, "emptyDrag").floatValue = 0.04f;
            });
            AssetDatabase.CreateAsset(mount, path + ".asset");
        }

        public static void Apply(GameObject root, VarunAirframe airframe)
        {
            var mounts = Mounts();
            Edit(OnlyOn(Find(root, "cockpit").gameObject, "WeaponManager"), so =>
            {
                var sets = Property(so, "hardpointSets");
                sets.arraySize = Stations.Length;
                for (var i = 0; i < Stations.Length; i++)
                {
                    var (name, points, options) = Stations[i];
                    var set = sets.GetArrayElementAtIndex(i);
                    set.FindPropertyRelative("name").stringValue = name;
                    set.FindPropertyRelative("precludingHardpointSets").arraySize = 0;
                    set.FindPropertyRelative("SymmetryWithPrev").boolValue = false;
                    set.FindPropertyRelative("SymmetryName").stringValue = "";
                    SetReferences(set.FindPropertyRelative("weaponOptions"), options.Select(o => mounts[o]).ToArray());
                    var hardpoints = set.FindPropertyRelative("hardpoints");
                    hardpoints.arraySize = points.Length;
                    for (var k = 0; k < points.Length; k++)
                    {
                        var part = VarunSections.Part(root, points[k].Section);
                        var place = new GameObject("station_" + points[k].Node).transform;
                        place.SetParent(part.transform, false);
                        var pylon = "varun_" + points[k].Node;
                        var hang = "Station_" + points[k].Node.Replace("Pylon_", "");
                        if (points[k].Node == "FuelTank")
                        {
                            place.position = new Vector3(0f, 0.63473f, -0.27650f);
                            foreach (var hull in new[] { "FuelTank_L", "FuelTank_R" })
                            {
                                var hit = root.AddComponent<MeshCollider>();
                                hit.enabled = false;
                                hit.sharedMaterial = root.GetComponent<MeshCollider>().sharedMaterial;
                                airframe.SetHull(root.transform, hull, hit);
                            }
                        }
                        else
                            airframe.Place(place, airframe.HasNode(hang) ? hang : points[k].Node);
                        var wingtip = points[k].Node is "Pylon_L3" or "Pylon_R3";
                        if (wingtip)
                        {
                            // Stock single mounts hang along -Y. Roll them outboard and clear the runner by 1 mm.
                            var side = Mathf.Sign(place.position.x);
                            place.rotation = Quaternion.AngleAxis(90f * side, Vector3.forward);
                            place.position += Vector3.right * (0.003f * side);
                        }
                        var offset = Vector3.zero;
                        if (points[k].Node is "Pylon_L1" or "Pylon_R1")
                        {
                            offset.x = 1.71f * Mathf.Sign(place.position.x) - place.position.x;
                            place.position += offset;
                        }
                        var hardpoint = hardpoints.GetArrayElementAtIndex(k);
                        hardpoint.FindPropertyRelative("transform").objectReferenceValue = place;
                        hardpoint.FindPropertyRelative("part").objectReferenceValue = part;
                        foreach (var list in new[] { "bayDoors", "pylonOptions", "BuiltInWeapons", "BuiltInTurrets" })
                            hardpoint.FindPropertyRelative(list).arraySize = 0;
                        // The hook mount draws its own varun_Hook, the one that swings down.
                        if (wingtip)
                            VarunSections.AddToDetailLevel(root, 0, airframe.AddMesh(part.transform, pylon));
                        else if (airframe.HasMesh(pylon) && points[k].Node != "Hook")
                        {
                            var skin = airframe.AddMesh(part.transform, pylon);
                            skin.transform.position += offset;
                            skin.enabled = false;
                            VarunSections.AddToDetailLevel(root, 0, skin);
                            var pylons = hardpoint.FindPropertyRelative("pylonOptions");
                            pylons.arraySize = 1;
                            var option = pylons.GetArrayElementAtIndex(0);
                            option.FindPropertyRelative("cargo").boolValue = false;
                            option.FindPropertyRelative("mount").objectReferenceValue = null;
                            option.FindPropertyRelative("renderer").objectReferenceValue = skin;
                        }
                        foreach (var link in new[] { "editorCameraPoint", "Pylon", "Plug" })
                            hardpoint.FindPropertyRelative(link).objectReferenceValue = null;
                        hardpoint.FindPropertyRelative("doorOpenDuration").floatValue = 0f;
                        hardpoint.FindPropertyRelative("HardpointIndex").intValue = points[k].Slot;
                    }
                }
            });
            foreach (var side in new[] { "_L", "_R" })
                Object.DestroyImmediate(Find(root, $"wing1a{side}/wing2{side}/pylon_wing{side}").gameObject);
            Debug.Log(Tag + $"stations: {string.Join(", ", Stations.Select(s => $"{s.Name} {s.Options.Length - 1}"))}");
        }

        public static void WriteLoadouts()
        {
            var mounts = Mounts();
            foreach (var (name, chosen) in Loadouts)
                for (var i = 0; i < Stations.Length; i++)
                    Require(chosen.Length == Stations.Length && Stations[i].Options.Contains(chosen[i]), $"{name} puts {chosen[i]} on {Stations[i].Name}, which can't carry it");
            Edit(AssetDatabase.LoadMainAssetAtPath(VarunBuild.ParametersPath), so =>
            {
                void Fill(SerializedProperty list, string[] chosen)
                {
                    list.arraySize = chosen.Length;
                    for (var i = 0; i < chosen.Length; i++)
                    {
                        list.GetArrayElementAtIndex(i).FindPropertyRelative("WeaponMount").objectReferenceValue = mounts[chosen[i]];
                        list.GetArrayElementAtIndex(i).FindPropertyRelative("CargoLoad.Units").arraySize = 0;
                    }
                }
                Fill(Property(so, "DefaultPlayerLoadout._mounts"), Loadouts[0].Mounts);
                var standard = Property(so, "StandardLoadouts");
                standard.arraySize = Loadouts.Length;
                for (var i = 0; i < Loadouts.Length; i++)
                {
                    var entry = standard.GetArrayElementAtIndex(i);
                    entry.FindPropertyRelative("disabled").boolValue = false;
                    entry.FindPropertyRelative("Name").stringValue = Loadouts[i].Name;
                    entry.FindPropertyRelative("FuelRatio").floatValue = 1f;
                    Fill(entry.FindPropertyRelative("loadout._mounts"), Loadouts[i].Mounts);
                }
            });
        }

        static Dictionary<string, Object> Mounts()
        {
            var wanted = new HashSet<string>(Stations.SelectMany(s => s.Options).Where(o => o != None));
            var found = new Dictionary<string, Object> { { None, null } };
            foreach (var guid in AssetDatabase.FindAssets("t:WeaponMount", new[] { "Assets/Blueprinter/_donotship", VarunBuild.Folder }))
            {
                var mount = AssetDatabase.LoadMainAssetAtPath(AssetDatabase.GUIDToAssetPath(guid));
                var key = mount == null ? null : new SerializedObject(mount).FindProperty("jsonKey")?.stringValue;
                if (key != null && wanted.Contains(key))
                    found[key] = mount;
            }
            Require(found.Count == wanted.Count + 1, "no weapon mount " + string.Join(", ", wanted.Where(w => !found.ContainsKey(w))));
            return found;
        }
    }
}
