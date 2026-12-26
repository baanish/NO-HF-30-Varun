using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;

namespace VarunEditor
{
    public static class VarunCockpit
    {
        [System.Serializable] class Layout
        {
            public VarunAirframe.MeshEntry[] meshes;
            public Vector3 joystick, throttle;
        }

        public static void Apply(GameObject root)
        {
            var layout = JsonUtility.FromJson<Layout>(File.ReadAllText(VarunAirframe.Source + "/cockpit.json"));
            var data = File.ReadAllBytes(VarunAirframe.Source + "/cockpit.bin");
            var meshes = layout.meshes.ToDictionary(entry => entry.node, entry => VarunAirframe.WriteMesh(entry, data));
            var material = PanelMaterial();
            var cockpit = Find(root, "cockpit");
            void Fit(string path, bool painted)
            {
                var part = Find(cockpit.gameObject, path);
                var renderer = part.GetComponent<MeshRenderer>();
                part.GetComponent<MeshFilter>().sharedMesh = meshes[part.name];
                if (painted)
                    renderer.sharedMaterials = new[] { material };
                else
                    Require(renderer.sharedMaterial != null, $"the cockpit lost the live material on {path}");
            }

            Fit("cockpit_interior", true);
            Fit("cockpit_interior_simple", true);
            Fit("targetScreen", false);
            Fit("cockpit_interior/warningLights", false);
            Fit("cockpit_interior/warningLightsTerrain", false);
            Fit("joystick", true);
            Fit("throttle", true);
            cockpit.Find("joystick").position = layout.joystick;
            cockpit.Find("throttle").position = layout.throttle;
            Edit(OnlyBelow(root, "Cockpit"), so =>
            {
                var lever = "throttles.Array.data[0].";
                Require(Property(so, lever + "rotation").boolValue && !Property(so, lever + "motion").boolValue,
                    "the throttle no longer pivots");
                Property(so, lever + "range").floatValue = 30f;
            });
        }

        static Material PanelMaterial()
        {
            const string folder = VarunBuild.Folder + "/Airframe/";
            var baseMaterial = AssetDatabase.LoadAssetAtPath<Material>(folder + "varun_Rubber.mat");
            Require(baseMaterial != null, "the cockpit needs the airframe's matte material");
            var panel = new Material(baseMaterial) { name = "varun_console" };
            var source = VarunAirframe.Source + "/varun_console";
            var atlas = VarunAirframe.ImportPaint(source + ".png");
            panel.SetTexture("_Basecolor", atlas);
            panel.SetTexture("_Livery", atlas);
            panel.SetTexture("_Normal", VarunAirframe.ImportPaint(source + "_n.png", normal: true));
            panel.SetTexture("_AO", VarunAirframe.ImportPaint(source + "_ao.png", linear: true));
            panel.SetTexture("_Metallic", VarunAirframe.ImportPaint(source + "_metal.png", linear: true, alpha: true));
            AssetDatabase.CreateAsset(panel, folder + "varun_console.mat");
            return panel;
        }
    }
}
