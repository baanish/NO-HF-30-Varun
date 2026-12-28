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
            var light = ImportEngine("light");
            foreach (var side in new[] { "L", "R" })
            {
                var engine = Find(root, "engine_" + side).gameObject;
                Edit(OnlyOn(engine, "Turbojet"), jet =>
                {
                    Property(jet, "turbineAudioVolume").floatValue = 0.96f;
                    var spool = ImportEngine("spool_" + side);
                    Property(jet, "exteriorSpoolSound").objectReferenceValue = spool;
                    Property(jet, "interiorSpoolSound").objectReferenceValue = ImportEngine("spool_inside_" + side);
                    Source(jet, "turbineSpoolAudio").clip = spool;
                    Source(jet, "turbineIntakeAudio").clip = ImportEngine("intake_" + side);
                });
                var nozzle = Find(engine, "nozzle_" + side).gameObject;
                Edit(OnlyOn(nozzle, "JetNozzle"), jet =>
                {
                    Property(jet, Burner + "afterburnerVolume").floatValue = 0.94f;
                    var roar = ImportEngine("reheat_" + side);
                    Property(jet, Burner + "exteriorSound").objectReferenceValue = roar;
                    Property(jet, Burner + "interiorSound").objectReferenceValue = ImportEngine("reheat_inside_" + side);
                    var near = Source(jet, Burner + "source");
                    near.clip = roar;
                    Source(jet, Burner + "distantSource").clip = ImportEngine("reheat_far_" + side);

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
                Property(aircraft, "flightSoundVolume").floatValue = 0.9f;
                var air = ImportEngine("air");
                Property(aircraft, "turbineAirExteriorSound").objectReferenceValue = air;
                Property(aircraft, "turbineAirInteriorSound").objectReferenceValue = ImportEngine("air_inside");
                Source(aircraft, "turbineAirAudio").clip = air;
                Source(aircraft, "intakeAirAudio").clip = ImportEngine("front");
                Source(aircraft, "intakeAirDistantAudio").clip = ImportEngine("front_far");
                Source(aircraft, "exhaustAirMinAudio").clip = ImportEngine("exhaust_low");
                Source(aircraft, "exhaustAirMaxAudio").clip = ImportEngine("exhaust_high");
                Source(aircraft, "exhaustAirDistantAudio").clip = ImportEngine("exhaust_far");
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

        static AudioClip ImportEngine(string name) => Import(name, 2);

        static AudioClip Import(string name, int channels = 1)
        {
            if (!AssetDatabase.IsValidFolder(Folder))
                AssetDatabase.CreateFolder(VarunBuild.Folder, "Audio");
            var file = $"varun_{name}.wav";
            var path = Folder + "/" + file;
            File.Copy(Path.Combine(Application.dataPath, "../Audio", file), Path.Combine(Application.dataPath, "..", path));
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (AudioImporter)AssetImporter.GetAtPath(path);
            importer.forceToMono = false;
            var settings = importer.defaultSampleSettings;
            settings.loadType = AudioClipLoadType.DecompressOnLoad;
            settings.compressionFormat = AudioCompressionFormat.PCM;
            settings.sampleRateSetting = AudioSampleRateSetting.PreserveSampleRate;
            importer.defaultSampleSettings = settings;
            importer.SaveAndReimport();
            var clip = AssetDatabase.LoadAssetAtPath<AudioClip>(path);
            Require(clip != null && clip.channels == channels, $"could not preserve channels for {path}");
            return clip;
        }
    }
}
