// VarunBuild: one Unity batch run that clones the stock Revoker (Fighter1) into the varun mod, turns the clone's parts into
// the Varun's airframe, gear, stations and two engines, gives it its own cockpit, head-up and damage displays, and builds
// the .nobp. tools/Build-Varun.ps1 calls it with the -clone* arguments
// that CloneAircraft.Clone reads, and -varunVersion and -varunOut. The mod folder is generated: every build deletes it and
// starts from a fresh clone, so the authoring always reads stock values and nothing in the folder is committed.

using System;
using System.Collections.Generic;
using System.Linq;
using Blueprinter;
using CloneAircraftTool;
using UnityEditor;
using UnityEngine;

namespace VarunEditor
{
    public static class VarunBuild
    {
        public const string Folder = "Assets/Blueprinter/Mods/varun";
        public const string Key = "baanish_varun";
        public const string PrefabPath = Folder + "/" + Key + ".prefab";
        public const string ParametersPath = Folder + "/" + Key + "Parameters.asset";
        public const string DefinitionPath = Folder + "/" + Key + ".asset";

        public static void Build()
        {
            if (AssetDatabase.IsValidFolder(Folder))
                Authoring.Require(AssetDatabase.DeleteAsset(Folder), $"could not delete {Folder}");
            CloneAircraft.Clone();
            JoinCarrier();

            var airframe = new VarunAirframe();
            var screen = VarunDisplays.WriteTacScreen();
            var damage = VarunDisplays.WriteDamageDisplay();
            VarunHook.WriteMount(airframe);
            VarunIntake.WriteMounts(airframe);
            VarunStations.WriteTank();
            Authoring.EditPrefab(PrefabPath, root =>
            {
                VarunSections.Apply(root, airframe);
                VarunGear.Apply(root, airframe);
                VarunStations.Apply(root, airframe);
                VarunIntake.FitSensors(root, airframe);
                VarunEngines.Apply(root, airframe);
                VarunAudio.Apply(root);
                VarunSections.DropMissingDetail(root);
                VarunSections.ListPaint(root, airframe.SkinMaterial);
                VarunDisplays.UseTacScreen(root, screen);
                VarunCockpit.Apply(root);
            });
            airframe.RequireAllUsed();
            VarunDisplays.UseDamageDisplay(damage);
            VarunDisplays.WriteHeadUpDisplays(VarunSections.HasAirbrake(airframe));
            VarunStations.WriteLoadouts();
            const float maxWeight = 12000f;
            Authoring.Edit(AssetDatabase.LoadMainAssetAtPath(ParametersPath), so =>
            {
                Authoring.Property(so, "aircraftName").stringValue = "HF-30 Varun";
                // The game finds these lift curves by their place in the list, never by name.
                var airfoils = Authoring.Property(so, "airfoils");
                for (var i = 0; i < airfoils.arraySize; i++)
                {
                    var curve = airfoils.GetArrayElementAtIndex(i).FindPropertyRelative("name");
                    curve.stringValue = curve.stringValue.Replace("Fighter1_", "varun_");
                }
                // Preserve the approach speed at every existing load. The AI multiplies this by sqrt(mass / maxWeight).
                Authoring.Property(so, "landingSpeed").floatValue = 90f * Mathf.Sqrt(maxWeight / 11000f);
                // Between the Compass (rank 1) and the Revoker and Vortex (rank 3), like the price.
                Authoring.Property(so, "rankRequired").intValue = 2;
            });
            VarunLiveries.Apply(airframe.SkinTexture);

            var definition = new SerializedObject(AssetDatabase.LoadMainAssetAtPath(DefinitionPath));
            Authoring.Property(definition, "code").stringValue = "HF-30";
            // The game offers a jet every workshop skin made for its tag, so the donor's tag would bring the Revoker's skins.
            Authoring.Property(definition, "WorkshopTag").stringValue = "HF-30 Varun";
            Authoring.Property(definition, "description").stringValue = "The HF-30 Varun is Primeva's light twin-engine naval strike fighter, a heavier-hitting alternative to the Compass. Small, quick to turn and cheap to field, it carries anti-tank and light ground attack missiles from carrier decks, but has a short range and a weak radar.";
            Authoring.Property(definition, "mapIcon").objectReferenceValue = VarunAirframe.ImportSprite("map_icon");
            Authoring.Property(definition, "mapIconSize").floatValue *= 14.3f / Authoring.Property(definition, "length").floatValue;
            Authoring.Property(definition, "length").floatValue = 14.3f;
            Authoring.Property(definition, "width").floatValue = 2f * VarunSections.Wingtip;
            Authoring.Property(definition, "height").floatValue = 5.1f;
            Authoring.Property(definition, "mass").floatValue = 7000f;
            // In millions: the Compass costs 21.8, the Revoker 65 and the Vortex 90.
            Authoring.Property(definition, "value").floatValue = 40f;
            // The Vortex is as long and has the same.
            Authoring.Property(definition, "visibleRange").floatValue = 2500f;
            // The wheels hang 2.02 m below the origin and sink about 4 cm under the jet's weight.
            Authoring.Property(definition, "spawnOffset").vector3Value = new Vector3(0f, 1.98f, -0.4f);
            Authoring.Property(definition, "restRotation").vector3Value = Vector3.zero;
            Authoring.Property(definition, "aircraftInfo.emptyWeight").floatValue = 7000f;
            Authoring.Property(definition, "aircraftInfo.maxWeight").floatValue = maxWeight;
            definition.ApplyModifiedPropertiesWithoutUndo();
            AssetDatabase.SaveAssets();

            VarunBundle.Build("HF-30 Varun", Argument("-varunVersion"), Argument("-varunOut"));
            Debug.Log(Authoring.Tag + "Build complete");
        }

        // The Hyperion's two fixed-wing deck spawns. Its hangar_R1 turns the jet on the lowered elevator, where wings this wide
        // can start inside the hull, and hangar_F is the helicopters'.
        static void JoinCarrier()
        {
            var hangars = AssetDatabase.LoadAssetAtPath<OpAddAircraftToHangars>(Folder + "/OpAddAircraftToHangars.asset");
            Authoring.Require(hangars != null && hangars.aircraftJsonKey == Key, "the clone has no hangar list");
            hangars.hangars.Add(new OpAddAircraftToHangars.HangarTarget { hangarUnitJsonKey = "FleetCarrier1", hangarNames = new List<string> { "hangar_R2", "hangar_R3" } });
            EditorUtility.SetDirty(hangars);
        }

        static string Argument(string name)
        {
            var arguments = Environment.GetCommandLineArgs();
            var at = Array.IndexOf(arguments, name);
            Authoring.Require(at >= 0 && at + 1 < arguments.Length, $"pass {name}");
            return arguments[at + 1];
        }
    }
}
