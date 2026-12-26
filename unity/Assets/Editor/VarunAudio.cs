using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;

namespace VarunEditor
{
    public static class VarunAudio
    {
        const string Folder = VarunBuild.Folder + "/Audio";
        const string Burner = "afterburners.Array.data[0].";

        public static void ApplyGun(SerializedObject gun)
        {
            Require(((Component)gun.targetObject).GetComponents<AudioSource>().Length == 2, "the twin gun needs start/end and loop sources");
            Property(gun, "fireStart").objectReferenceValue = Import("gun_start");
            Property(gun, "fireSustained").objectReferenceValue = Import("gun_sustained");
            Property(gun, "fireEnd").objectReferenceValue = Import("gun_end");
        }

        public static void Apply(GameObject root)
        {
            var light = Import("light");
            foreach (var side in new[] { "L", "R" })
            {
                var engine = Find(root, "engine_" + side).gameObject;
                Edit(OnlyOn(engine, "Turbojet"), jet =>
                {
                    var spool = Import("spool_" + side);
                    Property(jet, "exteriorSpoolSound").objectReferenceValue = spool;
                    Property(jet, "interiorSpoolSound").objectReferenceValue = Import("spool_inside_" + side);
                    Source(jet, "turbineSpoolAudio").clip = spool;
                    Source(jet, "turbineIntakeAudio").clip = Import("intake_" + side);
                });
                var nozzle = Find(engine, "nozzle_" + side).gameObject;
                Edit(OnlyOn(nozzle, "JetNozzle"), jet =>
                {
                    var roar = Import("reheat_" + side);
                    Property(jet, Burner + "exteriorSound").objectReferenceValue = roar;
                    Property(jet, Burner + "interiorSound").objectReferenceValue = Import("reheat_inside_" + side);
                    var near = Source(jet, Burner + "source");
                    near.clip = roar;
                    Source(jet, Burner + "distantSource").clip = Import("reheat_far_" + side);

                    var holder = new GameObject("reheat_ignition") { layer = nozzle.layer };
                    holder.transform.SetParent(nozzle.transform, false);
                    var ignition = CopyComponent(near, holder);
                    ignition.enabled = true;
                    ignition.clip = light;
                    ignition.volume = 0.45f;
                    ignition.loop = false;
                    ignition.playOnAwake = false;
                });
            }

            Edit(OnlyOn(root, "Aircraft"), aircraft =>
            {
                var air = Import("air");
                Property(aircraft, "turbineAirExteriorSound").objectReferenceValue = air;
                Property(aircraft, "turbineAirInteriorSound").objectReferenceValue = Import("air_inside");
                Source(aircraft, "turbineAirAudio").clip = air;
                Source(aircraft, "intakeAirAudio").clip = Import("front");
                Source(aircraft, "intakeAirDistantAudio").clip = Import("front_far");
                Source(aircraft, "exhaustAirMinAudio").clip = Import("exhaust_low");
                Source(aircraft, "exhaustAirMaxAudio").clip = Import("exhaust_high");
                Source(aircraft, "exhaustAirDistantAudio").clip = Import("exhaust_far");
            });

            var fold = Import("gear_fold");
            var latch = Import("gear_lock");
            var legs = root.GetComponentsInChildren<Component>(true).Where(c => c != null && c.GetType().Name == "LandingGear").ToArray();
            Require(legs.Length == 3, $"expected three gear legs, got {legs.Length}");
            foreach (var leg in legs)
            {
                Edit(leg, gear =>
                {
                    var travel = Mathf.Abs(Property(gear, "foldDegrees").floatValue) / Property(gear, "foldSpeed").floatValue;
                    Require(fold.length > 1f + travel, $"{leg.name} would run out of sound before the doors and leg lock");
                    Property(gear, "foldSound").objectReferenceValue = fold;
                    Property(gear, "latchSound").objectReferenceValue = latch;
                });
            }
            Edit(OnlyBelow(root, "Canopy"), canopy => Property(canopy, "ejectSound").objectReferenceValue = Import("canopy_eject"));
            var brake = root.GetComponents<Component>().SingleOrDefault(c => c != null && c.GetType().Name == "Airbrake");
            if (brake != null)
                Source(new SerializedObject(brake), "airbrakeSound").clip = Import("airbrake");
        }

        static AudioSource Source(SerializedObject owner, string field)
        {
            var source = Property(owner, field).objectReferenceValue as AudioSource;
            Require(source != null && source.loop, $"{owner.targetObject.name}.{field} needs a looping audio source");
            return source;
        }

        static AudioClip Import(string name)
        {
            if (!AssetDatabase.IsValidFolder(Folder))
                AssetDatabase.CreateFolder(VarunBuild.Folder, "Audio");
            var file = $"varun_{name}.wav";
            var path = Folder + "/" + file;
            File.Copy(Path.Combine(Application.dataPath, "../Audio", file), Path.Combine(Application.dataPath, "..", path));
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (AudioImporter)AssetImporter.GetAtPath(path);
            var settings = importer.defaultSampleSettings;
            settings.loadType = AudioClipLoadType.DecompressOnLoad;
            settings.compressionFormat = AudioCompressionFormat.PCM;
            settings.sampleRateSetting = AudioSampleRateSetting.PreserveSampleRate;
            importer.defaultSampleSettings = settings;
            importer.SaveAndReimport();
            var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(path);
            Require(clip != null && clip.channels == 1, $"could not import mono clip {path}");
            return clip;
        }
    }
}
