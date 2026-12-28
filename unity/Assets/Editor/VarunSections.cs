// VarunSections: turns the cloned Revoker's parts into the Varun's damage sections.
//
// The game finds systems, joints and damage through the donor's own components, so each Varun section takes over the
// matching Revoker part: its object moves to the section's place and gets the section's skin, distance mesh, hull, mass,
// lift and drag. Revoker parts with no match (middle fuselage, inner rear wing, wing tip, weapon bays) go, and
// every joint to one of them moves to the section that now fills that space. The stock names stay, because the damage
// display finds a part by name.
//
// The game applies a part's lift at its centre of mass and adds a turning force only for AeroPart.centerOfLift, so a part's
// lift direction sits on its centre of mass and centerOfLift carries the lift forward of it. The inner wings' LiftAhead sets
// the balance: with the wings' lift at their quarter chord (1.07 m and 0.38 m) the armed jet took five times the Revoker's
// control to hold and AI jets pitched out of control, and with none it ran out of elevon in a hard pull.

using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Animations;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunSections
    {
        public const float Wingtip = 4.498f;
        // Mass in kg, lift area and drag area in m2, fuel in kg. LiftAhead is how far in front of the centre of mass the lift
        // acts, in metres.
        class Section
        {
            public string Name, Path;
            public float Mass, Lift, Drag, Fuel, LiftAhead;
        }

        static IEnumerable<Section> Both(string name, string path, float mass, float lift, float drag, float fuel = 0f, float liftAhead = 0f)
        {
            foreach (var side in new[] { "_L", "_R" })
                yield return new Section
                {
                    Name = name + side, Path = path.Replace("*", side), Mass = mass, Lift = lift, Drag = drag, Fuel = fuel, LiftAhead = liftAhead,
                };
        }

        static readonly Section[] Sections = new[]
        {
            new Section { Name = "Fuselage", Path = "", Mass = 1430f, Lift = 3f, Drag = 0.4f, Fuel = 1300f },
            new Section { Name = "Fuselage_F", Path = "cockpit", Mass = 1400f, Lift = 1.6f, Drag = 0.1f },
            new Section { Name = "Nose", Path = "cockpit/nose", Mass = 300f, Lift = 0.5f, Drag = 0.03f },
            new Section { Name = "Tail", Path = "tail", Mass = 200f, Lift = 0.7f, Drag = 0.25f },
            new Section { Name = "FinBase", Path = "vstab1", Mass = 110f, Lift = 1.9f, Drag = 0.016f },
            new Section { Name = "FinTop", Path = "vstab1/vstab2", Mass = 70f, Lift = 1.3f },
            new Section { Name = "Rudder", Path = "vstab1/vstab2/rudder", Mass = 50f, Lift = 1.1f },
        }
            .Concat(Both("Cheek", "cockpit/cheek*", 150f, 0.65f, 0.02f))
            .Concat(Both("Canard", "cockpit/cheek*/canard*", 100f, 2.2f, 0.008f))
            .Concat(Both("Intake", "intake*", 130f, 0.4f, 0.04f))
            .Concat(Both("WingInner", "wing1a*", 300f, 6.6f, 0.08f, 240f, 0.49f))
            .Concat(Both("WingOuter", "wing1a*/wing2*", 130f, 3.4f, 0.02f, 60f))
            .Concat(Both("ElevonInner", "wing1a*/flap*", 90f, 1.6f, 0f))
            .Concat(Both("ElevonOuter", "wing1a*/wing2*/aileron*", 70f, 1.2f, 0f))
            .ToArray();

        // The canopy's 100 kg rides on the forward fuselage: the Canopy part the game ejects is not a damage section.
        static readonly Vector3 CanopyMassAt = new Vector3(0f, 0.67f, 3.65f);
        // The root's centre of mass in full physics is its hull's centre of volume (Aircraft.SetComplexPhysics).
        static readonly Vector3 RootMassAt = new Vector3(0f, 0.016f, -1.52f);
        static readonly Vector3 PilotEye = new Vector3(0f, 0.848f, 3.347f);

        public static void Apply(GameObject root, VarunAirframe airframe)
        {
            Require(root.transform.position == Vector3.zero && root.transform.rotation == Quaternion.identity, "the prefab's root is not at the origin");
            Restructure(root, HasAirbrake(airframe));
            foreach (var section in Sections)
                airframe.Place(At(root, section.Path), section.Name);
            foreach (var section in Sections)
                Shape(root, airframe, section);
            FitCanopy(root, airframe);
            if (HasAirbrake(airframe))
                FitAirbrake(root, airframe);
            FitLightStrips(root, airframe);
            PlaceEffects(root);
            Find(root, "cockpit/pilot").position += Vector3.up * 0.06f;
            var eye = Find(root, "cockpit/pilot/pilot/pilot_armature/pelvis/chest/neck/head/helmetCamPoint").position;
            Require(Vector3.Distance(eye, PilotEye) < 0.01f, $"the pilot's eye is at {eye}, not {PilotEye}");
            Debug.Log(Tag + $"sections: {Sections.Length}, {Sections.Sum(s => s.Mass)} kg without engines, {Sections.Sum(s => s.Fuel)} kg of fuel, {Sections.Sum(s => s.Lift)} m2");
        }

        public static Component Part(GameObject root, string section) =>
            OnlyOn(At(root, Sections.Single(s => s.Name == section).Path).gameObject, "AeroPart");

        // The game names a spawned aircraft, and so its root section, after its prefab.
        public static string PartName(string section)
        {
            if (section.StartsWith("Engine"))
                return section.Replace("Engine", "engine");
            var path = Sections.Single(s => s.Name == section).Path;
            return path == "" ? VarunBuild.Key : path.Substring(path.LastIndexOf('/') + 1);
        }

        static Transform At(GameObject root, string path) => path == "" ? root.transform : Find(root, path);

        public static bool HasAirbrake(VarunAirframe airframe) => airframe.HasMesh("varun_Airbrake_L");

        static void Restructure(GameObject root, bool keepAirbrake)
        {
            Transform Stock(string path) => Find(root, path);
            void Move(Transform child, Transform parent) => child.SetParent(parent, true);

            var fuselage = Stock("fuselage");
            var replacedBy = new Dictionary<Component, Component>();
            void Replace(Transform old, Transform by) => replacedBy[OnlyOn(old.gameObject, "AeroPart")] = OnlyOn(by.gameObject, "AeroPart");
            Replace(fuselage, root.transform);
            // The Revoker's forward fuselage takes crash damage and its cockpit doesn't. The Varun's one forward section is both.
            Edit(OnlyOn(Stock("fuselage/cockpit").gameObject, "AeroPart"), so =>
                so.CopyFromSerializedProperty(Property(new SerializedObject(OnlyOn(fuselage.gameObject, "AeroPart")), "impactDamage")));
            foreach (var side in new[] { "_L", "_R" })
            {
                var inner = Stock("fuselage/wing1a" + side);
                var outer = Stock($"fuselage/wing1a{side}/wing2{side}");
                var tip = Stock($"fuselage/wing1a{side}/wing2{side}/wingtip{side}");
                Replace(tip, outer);
                Replace(Stock("wing1b" + side), inner);
                Replace(Stock("weaponbay" + side), root.transform);
                Move(outer.Find("flap" + side), inner);
                foreach (var kept in new[] { "aileron", "navlight", "wingtipvortex" })
                    Move(tip.Find(kept + side), outer);
                Move(inner.Find("gearMount" + side), root.transform);
                Move(inner.Find("geardoor" + side), root.transform);
                Move(inner.Find("geardoor" + side + side.Substring(1)), root.transform);
                Move(inner, root.transform);
                Move(Stock("fuselage/intake" + side), root.transform);
                Move(Stock("tail/flareEjector" + side.Substring(1)), root.transform);
            }
            Move(Stock("fuselage/vaporCone"), root.transform);
            Move(Stock("fuselage/cockpit"), root.transform);
            CopyComponent(With(fuselage.gameObject, "emitters"), root);

            foreach (var part in root.GetComponentsInChildren<Component>(true).Where(c => c != null && c.GetType().Name == "AeroPart" && !replacedBy.ContainsKey(c)).ToList())
                MoveJoints(part, replacedBy);
            foreach (var side in new[] { "_L", "_R" })
            {
                // The inner elevon hangs on the inner wing. The Revoker's flap in its place hung on the outer one.
                SetJoints(OnlyOn(Stock("wing1a" + side + "/flap" + side).gameObject, "AeroPart"),
                    (OnlyOn(Stock("wing1a" + side).gameObject, "AeroPart"), null, 30000f),
                    (OnlyOn(Stock($"wing1a{side}/wing2{side}").gameObject, "AeroPart"), OnlyOn(Stock("wing1a" + side).gameObject, "AeroPart"), 10000f));
            }

            if (!keepAirbrake)
            {
                var airbrake = With(root, "airbrakeSound");
                var airbrakeSound = Property(new SerializedObject(airbrake), "airbrakeSound").objectReferenceValue;
                Object.DestroyImmediate(airbrake);
                Object.DestroyImmediate(airbrakeSound);
            }
            foreach (var gone in replacedBy.Keys.Select(c => c.gameObject)
                .Concat((keepAirbrake ? new string[0] : new[] { "airbrake_L", "airbrake_R" }).Concat(new[] { "ladder", "cockpit/slimelights_cockpit", "vstab1/vstab2/slimelights_tail_L" }).Select(p => Stock(p).gameObject)).ToList())
                Object.DestroyImmediate(gone);
            foreach (var side in new[] { "_L", "_R" })
                Object.DestroyImmediate(OnlyOn(Stock($"wing1a{side}/flap{side}").gameObject, "HighLiftDevice"));

            Purge(root, "damageMaterial.renderers");
            Purge(root, "groundEquipment");
            Purge(root, "connectedTanks");
            Purge(root, "dopplerSounds");
            var lights = With(root, "navLights");
            Edit(lights, so =>
            {
                var list = Property(so, "navLights");
                for (var i = list.arraySize - 1; i >= 0; i--)
                    if (list.GetArrayElementAtIndex(i).FindPropertyRelative("renderer").objectReferenceValue == null)
                        list.DeleteArrayElementAtIndex(i);
                Require(list.arraySize == 3, $"{list.arraySize} navigation lights left, expected the landing light and two wing tips");
                foreach (var (i, side) in new[] { (1, "_L"), (2, "_R") })
                    list.GetArrayElementAtIndex(i).FindPropertyRelative("part").objectReferenceValue = OnlyOn(Stock($"wing1a{side}/wing2{side}").gameObject, "AeroPart");
            });
            Edit(With(root, "ejectionPoints"), so =>
            {
                var points = Property(so, "ejectionPoints");
                for (var i = 0; i < points.arraySize; i++)
                    points.GetArrayElementAtIndex(i).FindPropertyRelative("part").objectReferenceValue = OnlyOn(root, "AeroPart");
            });
        }

        // Joints to a removed part go to the part in its place. Two joints that end up between the same parts add up.
        static void MoveJoints(Component part, Dictionary<Component, Component> replacedBy)
        {
            Component Now(Object old) => old == null ? null : replacedBy.TryGetValue((Component)old, out var by) ? by : (Component)old;
            var strengths = new List<(Component To, Component Tensor, float Break)>();
            var joints = Property(new SerializedObject(part), "joints");
            for (var i = 0; i < joints.arraySize; i++)
            {
                var joint = joints.GetArrayElementAtIndex(i);
                var to = Now(joint.FindPropertyRelative("connectedPart").objectReferenceValue);
                var tensor = Now(joint.FindPropertyRelative("tensor").objectReferenceValue);
                var strength = joint.FindPropertyRelative("breakForce").floatValue;
                if (to == part)
                    continue;
                if (tensor == part)
                    tensor = null;
                var same = strengths.FindIndex(s => s.To == to);
                if (same < 0)
                    strengths.Add((to, tensor, strength));
                else
                    strengths[same] = (to, strengths[same].Tensor, strengths[same].Break + strength);
            }
            if (joints.arraySize > 0)
                SetJoints(part, strengths.ToArray());
        }

        // Stock joints break at the same force and torque, so one number sets both. A new entry keeps the part's own break sound.
        public static void SetJoints(Component part, params (Component To, Component Tensor, float Break)[] joints)
        {
            Edit(part, so =>
            {
                var list = Property(so, "joints");
                Require(list.arraySize > 0, $"{part.name} has no joint to copy");
                list.arraySize = joints.Length;
                for (var i = 0; i < joints.Length; i++)
                {
                    var joint = list.GetArrayElementAtIndex(i);
                    joint.FindPropertyRelative("connectedPart").objectReferenceValue = joints[i].To;
                    joint.FindPropertyRelative("tensor").objectReferenceValue = joints[i].Tensor;
                    joint.FindPropertyRelative("breakForce").floatValue = joints[i].Break;
                    joint.FindPropertyRelative("breakTorque").floatValue = joints[i].Break;
                }
            });
        }

        static void Shape(GameObject root, VarunAirframe airframe, Section section)
        {
            var part = At(root, section.Path);
            var control = section.Name.StartsWith("Canard") || section.Name.StartsWith("Elevon") || section.Name == "Rudder";
            var skin = part;
            if (control)
            {
                skin = part.Find(part.name + "_visible");
                Require(skin != null, $"{part.name} has no moving skin");
                airframe.Place(skin, section.Name + "_hinge");
            }
            airframe.SetMesh(skin, "varun_" + section.Name);
            var distant = section.Path == "" ? part.Find("engine_lod1") : skin.Find(part.name + "_lod1");
            Require(distant != null, $"{part.name} has no distance mesh");
            distant.SetPositionAndRotation(skin.position, skin.rotation);
            airframe.SetMesh(distant, "varun_LOD1_" + section.Name);
            airframe.SetHull(part, section.Name);

            var massAt = section.Path == "" ? RootMassAt : airframe.MassAt(section.Name);
            if (section.Name == "Fuselage_F")
                massAt = Vector3.Lerp(massAt, CanopyMassAt, 100f / section.Mass);
            var centre = part;
            if (Vector3.Distance(part.position, massAt) > 0.001f)
            {
                centre = new GameObject(section.Name + "_centreOfMass").transform;
                centre.SetParent(part, false);
                centre.position = massAt;
            }
            var aeroPart = OnlyOn(part.gameObject, "AeroPart");
            Edit(aeroPart, so =>
            {
                Property(so, "mass").floatValue = section.Mass;
                Property(so, "centerOfMass").objectReferenceValue = centre;
                Property(so, "wingArea").floatValue = section.Lift;
                Property(so, "dragArea").floatValue = section.Drag;
                var direction = Property(so, "liftNormal");
                var lift = direction.objectReferenceValue as Transform;
                if (lift == null || lift == skin)
                {
                    lift = new GameObject(part.name + "_liftNormal").transform;
                    lift.SetParent(skin, false);
                    lift.rotation = Quaternion.identity;
                    direction.objectReferenceValue = lift;
                }
                lift.position = massAt;
                Property(so, "centerOfLift").vector3Value = Quaternion.Inverse(lift.rotation) * (Vector3.forward * section.LiftAhead);
            });

            var tank = part.GetComponents<Component>().SingleOrDefault(c => c.GetType().Name == "FuelTank");
            Require(tank != null == section.Fuel > 0f, $"{part.name} and its fuel tank do not match {section.Fuel} kg");
            if (tank != null)
                Edit(tank, so =>
                {
                    Property(so, "fuelCapacity").floatValue = section.Fuel;
                    // A torn-off tank empties the ones it lists, so a lost wing drains the next section in, as on the Revoker.
                    if (section.Path == "")
                        Property(so, "connectedTanks").arraySize = 0;
                    else
                        SetReferences(Property(so, "connectedTanks"), OnlyOn(part.parent.gameObject, "FuelTank"));
                });
            if (section.Name.StartsWith("Elevon"))
                FitElevon(root, part, skin, aeroPart, section.Name.StartsWith("ElevonInner"));
            if (section.Name.StartsWith("Canard"))
                Edit(OnlyOn(part.gameObject, "ControlSurface"), so => Property(so, "pitchRange").floatValue = 30f);
        }

        // Pitch and roll add up, and the shape was checked to 22 degrees. The elevons sit behind the balance point, so they
        // pitch the opposite way to the foreplanes.
        static void FitElevon(GameObject root, Transform part, Transform skin, Component aeroPart, bool inner)
        {
            var side = part.name.Substring(part.name.Length - 2);
            var stock = OnlyOn(Find(root, $"wing1a{side}/wing2{side}/aileron{side}").gameObject, "ControlSurface");
            var surface = inner ? CopyComponent(stock, part.gameObject) : stock;
            Edit(surface, so =>
            {
                Property(so, "attachedSurface").objectReferenceValue = aeroPart;
                Property(so, "visibleMesh").objectReferenceValue = skin.gameObject;
                Property(so, "pitchRange").floatValue = inner ? -14f : 0f;
                Property(so, "rollRange").floatValue = Mathf.Sign(Property(so, "rollRange").floatValue) * (inner ? 5f : 19f);
            });
        }

        // The game ejects the canopy frame and opens it on canopyHingeb. The windscreen stays on the cockpit section. Each has an
        // inner pane that the pilot sees and an outer one for everyone else.
        static void FitCanopy(GameObject root, VarunAirframe airframe)
        {
            var cockpit = Find(root, "cockpit");
            var hinge = Find(root, "cockpit/canopyHingea");
            airframe.Place(hinge, "Canopy_hinge");
            Find(root, "cockpit/canopyHingea/canopyHingeb").SetPositionAndRotation(hinge.position, hinge.rotation);
            var frame = Find(root, "cockpit/canopyHingea/canopyHingeb/canopyFrame");
            airframe.Place(frame, "Canopy");
            airframe.SetMesh(frame, "varun_Canopy");
            airframe.SetHull(frame, "Canopy");
            airframe.SetMesh(frame.Find("canopyGlass_exterior"), "varun_Canopy_glass");
            airframe.SetMesh(frame.Find("canopyGlass_interior"), "varun_Canopy_glass_inside");
            // The Revoker's own prefab names the canopy's distance mesh canard_R_lod1.
            airframe.SetMesh(frame.Find("canard_R_lod1"), "varun_LOD1_Canopy");
            foreach (var hidden in new[] { "canopyFrame_int", "canopyFrame_int_simple" })
                frame.Find(hidden).GetComponent<MeshFilter>().sharedMesh = null;
            Edit(OnlyOn(frame.gameObject, "Canopy"), so =>
            {
                Property(so, "mass").floatValue = 100f;
                Require(Property(so, "canopyHinges").arraySize == 1, "the canopy has more than one hinge");
                Property(so, "canopyHinges.Array.data[0].hingeAngle").floatValue = -airframe.Angle("Canopy");
            });
            Transform Pane(string name)
            {
                var pane = new GameObject(name) { layer = cockpit.gameObject.layer }.transform;
                pane.SetParent(cockpit, false);
                return pane;
            }
            var outside = airframe.SetMesh(Pane("windscreen_exterior"), "varun_Screen_glass");
            var inside = airframe.SetMesh(Pane("windscreen_interior"), "varun_Screen_glass_inside");
            var release = airframe.AddMesh(cockpit, "varun_Release_glass");
            var releaseInside = airframe.AddMesh(release.transform, "varun_Release_glass_inside");
            AddToDetailLevel(root, 0, outside, inside, release, releaseInside);
            AddToDetailLevel(root, 1, airframe.AddMesh(release.transform, "varun_LOD1_Release"));
            var aircraft = OnlyOn(root, "Aircraft");
            Append(aircraft, "exteriorRenderers", outside);
            Append(aircraft, "exteriorRenderers", release);
            Append(aircraft, "cockpitRenderers", inside);
            Append(aircraft, "cockpitRenderers", releaseInside);
            if (airframe.GlassIsUnwrapped)
            {
                var panes = new Renderer[] { frame.Find("canopyGlass_interior").GetComponent<MeshRenderer>(), releaseInside, inside };
                var cracking = VarunAirframe.WriteCrackingGlass();
                foreach (var pane in panes)
                    pane.sharedMaterials = new[] { cracking };
                Edit(OnlyOn(frame.gameObject, "Canopy"), so => SetReferences(Property(so, "glassRenderers"), panes));
            }
        }

        // The game's own airbrake turns both panels by one angle, open whenever the throttle is at zero. It also switches the
        // actuators' constraints on while the panels are off their seats, so they start switched off.
        static void FitAirbrake(GameObject root, VarunAirframe airframe)
        {
            var constraints = new List<Object>();
            foreach (var side in new[] { "_L", "_R" })
            {
                var panel = Find(root, "airbrake" + side);
                airframe.Place(panel, "Airbrake" + side);
                var skin = airframe.SetMesh(panel, "varun_Airbrake" + side);
                AddToDetailLevel(root, 0, skin);
                if (!airframe.HasMesh("varun_Airbrake_Rod" + side))
                    continue;
                Require(panel.parent == root.transform, $"airbrake{side} no longer rides on the fuselage");
                var cylinder = airframe.AddMesh(panel.parent, "varun_Airbrake_Cylinder" + side);
                var rod = airframe.AddMesh(panel, "varun_Airbrake_Rod" + side);
                AddToDetailLevel(root, 0, cylinder, rod);
                constraints.Add(AimAtEye(cylinder.transform, rod.transform, panel.parent, panel.right));
                constraints.Add(AimAtEye(rod.transform, cylinder.transform, panel.parent, panel.right));
            }
            Require(Mathf.Abs(airframe.Angle("Airbrake_L")) == Mathf.Abs(airframe.Angle("Airbrake_R")), "the airbrake panels open to different angles");
            Edit(With(root, "airbrakeSound"), so =>
            {
                Property(so, "maxAngle").floatValue = Mathf.Abs(airframe.Angle("Airbrake_L"));
                SetReferences(Property(so, "constraints"), constraints.ToArray());
                Property(so, "part").objectReferenceValue = OnlyOn(root, "AeroPart");
            });
        }

        // Keeps an actuator piece pointing at the other piece's eye, its twist held about the hinge.
        static AimConstraint AimAtEye(Transform piece, Transform other, Transform frame, Vector3 hinge)
        {
            var aim = piece.gameObject.AddComponent<AimConstraint>();
            aim.AddSource(new ConstraintSource { sourceTransform = other, weight = 1f });
            aim.aimVector = piece.InverseTransformDirection((other.position - piece.position).normalized);
            aim.upVector = piece.InverseTransformDirection(hinge);
            aim.worldUpType = AimConstraint.WorldUpType.ObjectRotationUp;
            aim.worldUpObject = frame;
            aim.worldUpVector = frame.InverseTransformDirection(hinge);
            aim.rotationAtRest = piece.localEulerAngles;
            aim.rotationOffset = Vector3.zero;
            aim.locked = true;
            aim.constraintActive = true;
            aim.enabled = false;
            return aim;
        }

        // They light with the navigation lights, in the game's own green.
        static void FitLightStrips(GameObject root, VarunAirframe airframe)
        {
            var lit = AssetDatabase.LoadAssetAtPath<Material>("Assets/Blueprinter/_donotship/Material/slimelight_on_PLACEHOLDER.mat");
            Require(lit != null, "the import has no lit strip material");
            foreach (var section in Sections.Where(s => airframe.HasMesh("varun_Strip_" + s.Name)))
            {
                var part = Part(root, section.Name);
                var strip = airframe.AddMesh(part.transform, "varun_Strip_" + section.Name);
                AddToDetailLevel(root, 0, strip);
                Edit(With(root, "navLights"), so =>
                {
                    var list = Property(so, "navLights");
                    list.arraySize++;
                    var light = list.GetArrayElementAtIndex(list.arraySize - 1);
                    light.FindPropertyRelative("renderer").objectReferenceValue = strip;
                    light.FindPropertyRelative("objects").arraySize = 0;
                    light.FindPropertyRelative("litMaterial").objectReferenceValue = lit;
                    light.FindPropertyRelative("part").objectReferenceValue = part;
                    light.FindPropertyRelative("gear").objectReferenceValue = null;
                    light.FindPropertyRelative("controlState").enumValueIndex = 1; // on with the gear down, or by the player's key
                });
            }
        }

        // Lights, vapour, flares and cameras have no place in the model yet. These are first positions, read off the skin.
        static void PlaceEffects(GameObject root)
        {
            foreach (var (side, x) in new[] { ("_L", -1f), ("_R", 1f) })
            {
                var outer = $"wing1a{side}/wing2{side}/";
                var lamp = Find(root, outer + "navlight" + side);
                lamp.GetComponent<MeshFilter>().sharedMesh = null;
                Find(root, $"{outer}navlight{side}/navlight_effects{side}").position = new Vector3(x * 4.410f, 0.1042f, -1.616f);
                Find(root, outer + "wingtipvortex" + side).position = new Vector3(x * Wingtip, 0.0682f, -3.440f);
                Find(root, $"wing1a{side}/wingVapor{side}").position = new Vector3(x * 1.9f, 0.35f, -0.3f);
                Find(root, "flareEjector" + side.Substring(1)).position = new Vector3(x * 0.75f, -0.75f, -3.6f);
            }
            Find(root, "vaporCone").position = new Vector3(0f, 0f, -0.6f);
            Find(root, "cockpit/nose/landingCamPoint").position = new Vector3(0f, -1.25f, -3.7f);
            Find(root, "cockpit/nose/targetCamRear").position = new Vector3(0f, 0.8f, -6.9f);
        }

        public static void AddToDetailLevel(GameObject root, int level, params Renderer[] renderers)
        {
            var group = root.GetComponentsInChildren<LODGroup>(true).Single();
            var levels = group.GetLODs();
            levels[level].renderers = levels[level].renderers.Where(r => r != null).Concat(renderers).ToArray();
            group.SetLODs(levels);
        }

        // The game puts the livery and the damage on the first material of the renderers a section lists, and adds the
        // section's own renderer only to an empty list. The distance meshes have to be listed to keep the paint.
        public static void ListPaint(GameObject root, Material skin)
        {
            var listed = new HashSet<Object>();
            var sections = root.GetComponentsInChildren<Component>(true).Where(c => c != null && c.GetType().Name == "AeroPart").ToDictionary(c => c.gameObject);
            foreach (var section in sections.Values)
            {
                var list = Property(new SerializedObject(section), "damageMaterial.renderers");
                for (var i = 0; i < list.arraySize; i++)
                    listed.Add(list.GetArrayElementAtIndex(i).objectReferenceValue);
            }
            foreach (var renderer in root.GetComponentsInChildren<Renderer>(true).Where(r => r.sharedMaterials.FirstOrDefault() == skin && !listed.Contains(r)))
            {
                var owner = renderer.transform;
                while (!sections.ContainsKey(owner.gameObject))
                    owner = owner.parent;
                Append(sections[owner.gameObject], "damageMaterial.renderers", renderer);
                listed.Add(renderer);
            }
            Debug.Log(Tag + $"paint: {listed.Count} renderers take the livery");
        }

        public static void DropMissingDetail(GameObject root)
        {
            var group = root.GetComponentsInChildren<LODGroup>(true).Single();
            var levels = group.GetLODs();
            for (var i = 0; i < levels.Length; i++)
                levels[i].renderers = levels[i].renderers.Where(r => r != null).ToArray();
            group.SetLODs(levels);
        }

        // The one component on the object with this field, for game types whose names say less than their fields.
        public static Component With(GameObject owner, string field)
        {
            var found = owner.GetComponents<Component>().Where(c => c != null && new SerializedObject(c).FindProperty(field) != null).ToList();
            Require(found.Count == 1, $"{owner.name} has {found.Count} components with a field {field}, expected 1");
            return found[0];
        }

        static void Append(Component owner, string array, Object value)
        {
            Edit(owner, so =>
            {
                var list = Property(so, array);
                list.arraySize++;
                list.GetArrayElementAtIndex(list.arraySize - 1).objectReferenceValue = value;
            });
        }

        // Drops removed objects from every list with this name.
        public static void Purge(GameObject root, string array)
        {
            foreach (var component in root.GetComponentsInChildren<Component>(true).Where(c => c != null && !(c is Transform)))
            {
                var so = new SerializedObject(component);
                var list = so.FindProperty(array);
                if (list == null || !list.isArray)
                    continue;
                var kept = Enumerable.Range(0, list.arraySize).Select(i => list.GetArrayElementAtIndex(i).objectReferenceValue).Where(v => v != null).ToArray();
                if (kept.Length == list.arraySize)
                    continue;
                SetReferences(list, kept);
                so.ApplyModifiedPropertiesWithoutUndo();
            }
        }
    }
}
