// VarunEngines: replaces the Revoker's one engine with the Varun's left and right engines.
//
// The stock Turbojet sits on the aircraft's root, but the game finds an engine by the part it sits on (cockpit engine panel
// by part name, system status, damage display, power supply), one engine per part. So each engine is a damage section of its
// own, engine_L and engine_R, the way the Ifrit does it, with its own turbojet, nozzle, thrust point, flame, glow, heat haze
// and sounds. The stock nozzle and heat haze are copied to each side, then removed with the root's turbojet. Everything that
// listed the single engine lists both.
//
// The engines are fixed to the fuselage: 750 kg each is too much to hang from the 200 kg tail section.
// Heat per nozzle stays stock, because a heat seeker picks one of an aircraft's sources at random and never adds them up
// (Unit.GetIRSource). The nozzles don't turn the thrust: only their petals open and shut, in the plugin. An engine fails with its own part or its own intake only.

using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunEngines
    {
        // Per engine: 50 kN dry and 75 kN in full afterburner. A turbojet at full throttle gives 0.99816 of its maxThrust
        // (94,825 N measured from the Revoker's 95,000). Fuel flow follows the Revoker's flow for the same thrust.
        const float DryThrust = 50000f;
        const float AfterburnerThrust = DryThrust * 0.5f;
        internal const float RatedThrust = DryThrust + AfterburnerThrust;
        const float MaxThrust = DryThrust / 0.99816f;
        const float FuelIdle = 0.095f * DryThrust / 36000f;
        const float FuelDry = 0.57f * DryThrust / 36000f;
        const float FuelAfterburner = AfterburnerThrust / 10000f;
        const float EngineMass = 750f;
        const float LiftArea = 0.4f;
        const float DragArea = 0.15f;
        // Fits the stock flame to the Varun's 0.33 m nozzle exit, starting at its rear edge.
        const float NozzleScale = 0.585f;
        const float ExitRadius = 0.33f;
        const float OpenPetalLength = 0.446f;

        // The Ifrit's engine fire voice lines.
        const string LeftFireVoice = "59071ee72741a2f4cb630983e2b15de5";
        const string RightFireVoice = "3e593e3bf903d4d469a82a8baf703d80";

        class Engine
        {
            public GameObject Part;
            public Component Nozzle;
            public ParticleSystem Haze;
        }

        public static void Apply(GameObject root, VarunAirframe airframe)
        {
            var tail = Find(root, "tail").gameObject;
            var stockJet = OnlyOn(root, "Turbojet");
            var stockNozzle = OnlyOn(Find(root, "tail/nozzle").gameObject, "JetNozzle");
            var stockHaze = Find(root, "tail/heat_haze").GetComponent<ParticleSystem>();
            var spool = Property(new SerializedObject(stockJet), "turbineSpoolAudio").objectReferenceValue as AudioSource;
            var intake = Property(new SerializedObject(stockJet), "turbineIntakeAudio").objectReferenceValue as AudioSource;
            Require(spool != null && intake != null, "the stock Turbojet has no spool or intake sound");
            // The nozzle's own skin is the Revoker's. The Varun's petals are part of its engine section.
            Object.DestroyImmediate(stockNozzle.GetComponent<MeshRenderer>());
            Object.DestroyImmediate(stockNozzle.GetComponent<MeshFilter>());

            var left = AddEngine(root, airframe, tail, stockJet, stockNozzle, stockHaze, spool, intake, "L", "LEFT ENGINE FIRE", LeftFireVoice);
            var right = AddEngine(root, airframe, tail, stockJet, stockNozzle, stockHaze, spool, intake, "R", "RIGHT ENGINE FIRE", RightFireVoice);

            ReplaceInArray(OnlyOn(root, "Aircraft"), "nozzles", stockNozzle, left.Nozzle, right.Nozzle);
            var power = OnlyOn(root, "PowerSupply");
            ReplaceInArray(power, "powerSources", root, left.Part, right.Part);
            Edit(power, so => Property(so, "chargePerRPM").floatValue *= 0.5f);
            ReplaceInArray(OnlyBelow(root, "Cockpit"), "engineSources", root, left.Part, right.Part);
            // SetGlobalParticles.Start would put the haze back in world space.
            ReplaceInArray(OnlyOn(root, "SetGlobalParticles"), "systems", stockHaze);
            SplitDownwash(OnlyBelow(root, "Downwash"), left, right);
            SplitDetailLevels(root, stockNozzle.gameObject, stockHaze.gameObject, left, right);

            Object.DestroyImmediate(stockJet);
            Object.DestroyImmediate(spool);
            Object.DestroyImmediate(intake);
            Object.DestroyImmediate(stockNozzle.gameObject);
            Object.DestroyImmediate(stockHaze.gameObject);
            Debug.Log(Tag + $"engines: engine_L and engine_R, {EngineMass} kg each");
        }

        static Engine AddEngine(GameObject root, VarunAirframe airframe, GameObject tail, Component stockJet, Component stockNozzle, ParticleSystem stockHaze,
            AudioSource stockSpool, AudioSource stockIntake, string side, string failureMessage, string failureVoice)
        {
            var part = new GameObject("engine_" + side) { layer = tail.layer };
            part.transform.SetParent(root.transform, false);
            airframe.Place(part.transform, "Engine_" + side);
            CopyComponent(tail.GetComponent<MeshCollider>(), part);
            airframe.SetHull(part.transform, "Engine_" + side);
            var skin = airframe.SetMesh(part.transform, "varun_Engine_" + side);
            var distant = new GameObject($"engine_{side}_lod1") { layer = tail.layer }.transform;
            distant.SetParent(part.transform, false);
            var distantSkin = airframe.SetMesh(distant, "varun_LOD1_Engine_" + side);
            VarunSections.AddToDetailLevel(root, 0, skin);
            if (airframe.HasMesh("varun_Petals_" + side))
                VarunSections.AddToDetailLevel(root, 0, airframe.AddOpeningMesh(part.transform, "varun_Petals_" + side));
            VarunSections.AddToDetailLevel(root, 1, distantSkin);

            var tailPart = OnlyOn(tail, "AeroPart");
            var aeroPart = CopyComponent(tailPart, part);
            Edit(aeroPart, so =>
            {
                Property(so, "mass").floatValue = EngineMass;
                Property(so, "wingArea").floatValue = LiftArea;
                Property(so, "dragArea").floatValue = DragArea;
                Property(so, "centerOfMass").objectReferenceValue = part.transform;
                Property(so, "liftNormal").objectReferenceValue = part.transform;
                Property(so, "centerOfLift").vector3Value = Vector3.zero;
                SetReferences(Property(so, "damageMaterial.renderers"), skin);
            });
            VarunSections.SetJoints(aeroPart, (OnlyOn(root, "AeroPart"), null, 60000f), (tailPart, tailPart, 20000f));

            var nozzleObject = Object.Instantiate(stockNozzle.gameObject, part.transform);
            nozzleObject.name = "nozzle_" + side;
            airframe.Place(nozzleObject.transform, "Nozzle_" + side);
            nozzleObject.transform.localScale = Vector3.one * NozzleScale;
            var haze = Object.Instantiate(stockHaze.gameObject, part.transform).GetComponent<ParticleSystem>();
            haze.gameObject.name = "heat_haze_" + side;
            FitHaze(haze, nozzleObject.transform);

            var spool = CopyComponent(stockSpool, part);
            var intake = CopyComponent(stockIntake, part);
            var nozzle = OnlyOn(nozzleObject, "JetNozzle");
            var jet = CopyComponent(stockJet, part);
            var voice = AssetDatabase.LoadAssetAtPath<AudioClip>(AssetDatabase.GUIDToAssetPath(failureVoice));
            Require(voice != null, $"no engine fire voice line {failureVoice}");
            Edit(jet, so =>
            {
                Property(so, "maxThrust").floatValue = MaxThrust;
                Property(so, "fuelConsumptionMin").floatValue = FuelIdle;
                Property(so, "fuelConsumptionMax").floatValue = FuelDry;
                Property(so, "thrustVectoring").vector3Value = Vector3.zero;
                Property(so, "vectoringTransforms").arraySize = 0;
                Property(so, "turbineSpoolAudio").objectReferenceValue = spool;
                Property(so, "turbineIntakeAudio").objectReferenceValue = intake;
                SetReferences(Property(so, "nozzles"), nozzle);
                SetReferences(Property(so, "criticalParts"), aeroPart, OnlyOn(Find(root, "intake_" + side).gameObject, "AeroPart"));
                Property(so, "failureMessage").stringValue = failureMessage;
                Property(so, "failureMessageAudio").objectReferenceValue = voice;
            });
            Edit(nozzle, so =>
            {
                Property(so, "part").objectReferenceValue = aeroPart;
                Property(so, "turbojet").objectReferenceValue = jet;
                Property(so, "heatHaze.system").objectReferenceValue = haze;
                Property(so, "heatHaze.sizeMin").floatValue = 0.4f;
                Property(so, "heatHaze.sizeMax").floatValue = 2f * ExitRadius;
                Property(so, "heatHaze.speedMin").floatValue = 3f;
                Property(so, "heatHaze.speedMax").floatValue = 24f;
                Property(so, "heatHaze.lifeMin").floatValue = 0.6f;
                Property(so, "heatHaze.lifeMax").floatValue = 0.2f;
                Property(so, "heatHaze.airspeedLifeFactor").floatValue = 0.002f;
                Property(so, "vectorTransforms").arraySize = 0;
                Require(Property(so, "afterburners").arraySize == 1, "the stock nozzle has more than one afterburner stage");
                Property(so, "afterburners.Array.data[0].thrust").floatValue = AfterburnerThrust;
                Property(so, "afterburners.Array.data[0].fuelConsumption").floatValue = FuelAfterburner;
            });
            return new Engine { Part = part, Nozzle = nozzle, Haze = haze };
        }

        static void FitHaze(ParticleSystem haze, Transform nozzle)
        {
            // Even a rotated billboard's nearest corner must stay behind the fully open petals.
            var aft = -nozzle.forward;
            haze.transform.SetPositionAndRotation(nozzle.position + aft * (OpenPetalLength + Mathf.Sqrt(2f) * ExitRadius), Quaternion.LookRotation(aft, nozzle.up));
            var main = haze.main;
            main.playOnAwake = false;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            main.startSize = 2f * ExitRadius;
            haze.GetComponent<ParticleSystemRenderer>().renderMode = ParticleSystemRenderMode.Billboard;
            var size = haze.sizeOverLifetime;
            size.enabled = false;
            var shape = haze.shape;
            shape.enabled = false;
            var inherit = haze.inheritVelocity;
            inherit.enabled = false;
            var force = haze.forceOverLifetime;
            force.enabled = false;
            var external = haze.externalForces;
            external.enabled = false;
            var limit = haze.limitVelocityOverLifetime;
            limit.enabled = false;
        }

        static void SplitDownwash(Component downwash, Engine left, Engine right)
        {
            Edit(downwash, so =>
            {
                var sources = Property(so, "downwashSources");
                Require(sources.arraySize == 1, $"the stock downwash has {sources.arraySize} sources, expected 1");
                sources.arraySize = 2;
                foreach (var (engine, i) in new[] { (left, 0), (right, 1) })
                {
                    var source = sources.GetArrayElementAtIndex(i);
                    source.FindPropertyRelative("thrustSourceObject").objectReferenceValue = engine.Part;
                    source.FindPropertyRelative("castTransform").objectReferenceValue = engine.Nozzle.transform;
                    source.FindPropertyRelative("maxThrust").floatValue = RatedThrust;
                }
            });
        }

        // The aircraft's one LODGroup lists the flame, glow and haze renderers; each level gets both copies of what it had.
        static void SplitDetailLevels(GameObject root, GameObject stockNozzle, GameObject stockHaze, Engine left, Engine right)
        {
            var groups = root.GetComponentsInChildren<LODGroup>(true);
            Require(groups.Length == 1, $"{groups.Length} LODGroups, expected 1");
            Renderer Copy(Renderer renderer, GameObject stock, GameObject copy) =>
                copy.GetComponentsInChildren<Renderer>(true)[System.Array.IndexOf(stock.GetComponentsInChildren<Renderer>(true), renderer)];
            var levels = groups[0].GetLODs();
            var split = 0;
            for (var i = 0; i < levels.Length; i++)
            {
                levels[i].renderers = levels[i].renderers.Where(renderer => renderer != null).SelectMany(renderer =>
                {
                    if (renderer.transform.IsChildOf(stockNozzle.transform))
                    {
                        split++;
                        return new[] { Copy(renderer, stockNozzle, left.Nozzle.gameObject), Copy(renderer, stockNozzle, right.Nozzle.gameObject) };
                    }
                    if (renderer.transform.IsChildOf(stockHaze.transform))
                    {
                        split++;
                        return new[] { Copy(renderer, stockHaze, left.Haze.gameObject), Copy(renderer, stockHaze, right.Haze.gameObject) };
                    }
                    return new[] { renderer };
                }).ToArray();
            }
            Require(split > 0, "the LODGroup lists none of the stock nozzle's renderers");
            groups[0].SetLODs(levels);
        }
    }
}
