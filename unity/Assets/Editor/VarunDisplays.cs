// VarunDisplays: the aircraft's own copies of the Revoker's cockpit screen and damage display, each showing two engines.
// The cockpit screen's engine panel finds its engine by part name (EngineTelemetry.engineName), so it becomes two half-width
// panels. The damage display lights the indicator named after an engine's failure message (StatusDisplay) and tints the image
// named after a damaged part, so it gets a left and a right of each. The stock prefabs are never changed.

using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Video;
using static VarunEditor.Authoring;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class VarunDisplays
    {
        const string Stock = "Assets/Blueprinter/_donotship/GameObject/";
        const float GaugeMaxThrust = 56000f;

        public static GameObject WriteTacScreen()
        {
            var bootVideo = ImportBootVideo();
            return CopyPrefab("tacScreen_fighter1_PLACEHOLDER.prefab", "baanish_varun_tacScreen", root =>
            {
                var left = Find(root, "Canvas/MainRight/engPanel1").gameObject;
                var right = Object.Instantiate(left, left.transform.parent);
                right.transform.SetSiblingIndex(left.transform.GetSiblingIndex() + 1);
                var centre = ((RectTransform)left.transform).anchoredPosition;
                var width = ((RectTransform)left.transform).sizeDelta.x;
                LayOutPanel(left, "engine_L", "LEFT", centre, width, -1f);
                LayOutPanel(right, "engine_R", "RIGHT", centre, width, 1f);
                FitBootVideo(OnlyBelow(root, "BootHandler"), bootVideo);
                LayOutWeapons(Find(root, "Canvas/MainRight/WeaponPanel"));
            });
        }

        // The weapon diagram's eight slots, in the order VarunStations numbers its stations: the seven from the jet's right
        // wing tip to its left, then the one under the right intake. The diagram looks at the jet from the front, so the
        // right wing is on the left. Each slot starts as one of the Revoker's six, whose gun slot goes. Station is in metres:
        // across from the centreline, up from the nose tip.
        static readonly (string Stock, string Label, float Box, Vector2 Station)[] WeaponSlots =
        {
            ("TipR", "R.OUT", -189f, new Vector2(-4.351f, 0.0682f)), ("PylonR", "R.MID", -135f, new Vector2(-2.85f, -0.07f)), ("PylonR", "R.INR", -81f, new Vector2(-1.71f, -0.07f)),
            ("Bay", "CNTR", 27f, new Vector2(0f, Belly)),
            ("PylonL", "L.INR", 81f, new Vector2(1.71f, -0.07f)), ("PylonL", "L.MID", 135f, new Vector2(2.85f, -0.07f)), ("TipL", "L.OUT", 189f, new Vector2(4.351f, 0.0682f)),
            ("PylonR", "R.INT", -27f, new Vector2(-0.638f, -0.59f)),
        };
        // The size at which the fin just fits under the top of the panel while the belly's mark clears the boxes below it.
        const float UnitsPerMetre = 23.6f, BellyOnPanel = 13.6f, Belly = -0.75f;

        [System.Serializable] class FrontView { public float pixelsPerMetre, zeroRow; }

        // Swaps in the Varun's own front view, and returns where a point of the jet falls on it.
        static System.Func<Vector2, Vector2> DrawFrontView(RectTransform picture)
        {
            var view = JsonUtility.FromJson<FrontView>(File.ReadAllText(VarunAirframe.Source + "/front_profile.json"));
            var sprite = VarunAirframe.ImportSprite("front_profile");
            Edit(Image(picture), so => Property(so, "m_Sprite").objectReferenceValue = sprite);
            picture.sizeDelta = sprite.rect.size / view.pixelsPerMetre * UnitsPerMetre;
            var middle = (view.zeroRow - sprite.rect.height / 2f) / view.pixelsPerMetre;
            picture.anchoredPosition = new Vector2(0f, BellyOnPanel - (Belly - middle) * UnitsPerMetre * picture.localScale.y);
            return station => new Vector2(station.x, station.y - middle) * UnitsPerMetre;
        }

        static void LayOutWeapons(Transform panel)
        {
            var diagram = panel.GetComponents<Component>().Single(c => c != null && new SerializedObject(c).FindProperty("pylonElementSets") != null);
            var onPicture = DrawFrontView((RectTransform)panel.Find("frontProfile"));
            string MarkOf(string stock) => "frontProfile/hardpoint_" + (stock == "Bay" ? "BayL" : stock);
            var slots = WeaponSlots.Select((slot, i) =>
            {
                Transform Copy(string path, string name)
                {
                    var stock = panel.Find(path);
                    Require(stock != null, $"the weapon diagram has no {path}");
                    var copy = Object.Instantiate(stock.gameObject, stock.parent).transform;
                    copy.name = name + "_" + i;
                    return copy;
                }
                var box = (RectTransform)Copy("Box_" + slot.Stock, "Box");
                box.anchoredPosition = new Vector2(slot.Box, box.anchoredPosition.y);
                box.sizeDelta = new Vector2(50f, box.sizeDelta.y);
                var mark = (RectTransform)Copy(MarkOf(slot.Stock), "hardpoint");
                mark.anchoredPosition = onPicture(slot.Station) + mark.sizeDelta.y / 2f * Vector2.down;
                foreach (var text in new[] { "Title", "WPN", "Value" })
                    box.Find(text).localScale *= 0.7f;
                Edit(Text(box.Find("Title")), so => Property(so, "m_text").stringValue = slot.Label);
                return (Images: new[] { Image(mark), Image(box), Image(box.Find("Border")) }, Texts: new[] { "Title", "WPN", "Value" }.Select(t => Text(box.Find(t))).ToArray());
            }).ToArray();
            Edit(diagram, so =>
            {
                var sets = Property(so, "pylonElementSets");
                sets.arraySize = slots.Length;
                for (var i = 0; i < slots.Length; i++)
                {
                    SetReferences(sets.GetArrayElementAtIndex(i).FindPropertyRelative("pylonImages"), slots[i].Images);
                    SetReferences(sets.GetArrayElementAtIndex(i).FindPropertyRelative("pylonTexts"), slots[i].Texts);
                }
            });
            foreach (var stock in new[] { "TipR", "PylonR", "Bay", "Gun", "PylonL", "TipL" })
            {
                Object.DestroyImmediate(panel.Find("Box_" + stock).gameObject);
                Object.DestroyImmediate(panel.Find(MarkOf(stock)).gameObject);
            }
        }

        static Object Image(Transform on) => on.GetComponents<Component>().Single(c => c != null && new SerializedObject(c).FindProperty("m_Sprite") != null);
        static Object Text(Transform on) => on.GetComponents<Component>().Single(c => c != null && new SerializedObject(c).FindProperty("m_text") != null);

        // Both throttle gauges write AIRBRAKE at zero throttle, which is wrong on an airframe without one.
        public static void WriteHeadUpDisplays(bool airbrake)
        {
            Edit(AssetDatabase.LoadMainAssetAtPath(VarunBuild.ParametersPath), so =>
            {
                foreach (var (field, stock, name) in new[] { ("HUDExtras", "Fighter1_HUDExtras_PLACEHOLDER.prefab", "baanish_varun_HUDExtras"),
                    ("physicalHUDExtras", "Fighter1_PhysicalHUDExtras_PLACEHOLDER.prefab", "baanish_varun_PhysicalHUDExtras") })
                    Property(so, field).objectReferenceValue = CopyPrefab(stock, name, root =>
                    {
                        var gauges = root.GetComponentsInChildren<Component>(true).Where(c => c != null)
                            .Where(c => new SerializedObject(c).FindProperty("airbrake")?.propertyType == SerializedPropertyType.Boolean).ToList();
                        Require(gauges.Count == 1, $"{stock} has {gauges.Count} throttle gauges, expected 1");
                        Edit(gauges[0], gauge =>
                        {
                            Property(gauge, "airbrake").boolValue = airbrake;
                            var region = Property(gauge, "throttleRegions.Array.data[0].name");
                            Require(region.stringValue == "AIRBRAKE", $"{stock}'s first throttle region is {region.stringValue}, not AIRBRAKE");
                            if (!airbrake)
                                region.stringValue = "IDLE";
                        });
                        KeepStartUpOrder(root);
                    });
            });
        }

        // The start-up animation shows the fuel and throttle gauges first. It lists them as components of the game's own gauge
        // prefabs, which a mod can't link to, and only reads their types, so the copy's own gauges stand in.
        static void KeepStartUpOrder(GameObject root)
        {
            foreach (var screen in root.GetComponentsInChildren<Component>(true).Where(c => c != null && new SerializedObject(c).FindProperty("appsToShowFirst") != null))
                Edit(screen, so =>
                {
                    var first = Property(so, "appsToShowFirst");
                    var types = Enumerable.Range(0, first.arraySize).Select(i => first.GetArrayElementAtIndex(i).objectReferenceValue.GetType()).Distinct().ToList();
                    SetReferences(first, types.SelectMany(type => root.GetComponentsInChildren(type, true).Take(1)).ToArray());
                });
        }

        static VideoClip ImportBootVideo()
        {
            const string file = "varun_boot.webm";
            const string path = VarunBuild.Folder + "/" + file;
            File.Copy(Path.Combine(VarunAirframe.Source, file), Path.Combine(Application.dataPath, "..", path), true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (VideoClipImporter)AssetImporter.GetAtPath(path);
            var settings = importer.defaultTargetSettings;
            if (settings.enableTranscoding)
            {
                settings.enableTranscoding = false;
                importer.defaultTargetSettings = settings;
                importer.SaveAndReimport();
            }
            var clip = AssetDatabase.LoadAssetAtPath<VideoClip>(path);
            Require(clip != null && clip.width == 1024 && clip.height == 512 && clip.frameCount == 240, $"bad boot video {path}");
            return clip;
        }

        static void FitBootVideo(Component handler, VideoClip clip)
        {
            foreach (var path in new[] { "BootTitle", "BootContent/TextContainer/BootText" })
                Edit(Text(Find(handler.gameObject, path)), so => Property(so, "m_text").stringValue = "");
            Edit(handler, so =>
            {
                Property(so, "bootSequence").objectReferenceValue = null;
                Edit(Property(so, "bootVideoPlayer").objectReferenceValue, video => Property(video, "m_VideoClip").objectReferenceValue = clip);
            });
        }

        static void LayOutPanel(GameObject panel, string engine, string label, Vector2 centre, float width, float side)
        {
            panel.name = "engPanel_" + engine;
            var rect = (RectTransform)panel.transform;
            rect.sizeDelta = new Vector2(width * 0.5f - 4f, rect.sizeDelta.y);
            rect.anchoredPosition = centre + new Vector2(side * width * 0.25f * rect.localScale.x, 0f);
            Place(panel, "EngName", -62f, 50f, 0.5f);
            Place(panel, "status", 36f, 50f, 0.5f);
            Place(panel, "ThrustGauge1", -28f, -10f, 0.68f);
            Place(panel, "RPMGauge1", 70f, -10f, 0.68f);
            var name = Find(panel, "EngName").GetComponents<Component>().Single(c => new SerializedObject(c).FindProperty("m_text") != null);
            Edit(name, so => Property(so, "m_text").stringValue = label);
            Edit(OnlyOn(panel, "EngineTelemetry"), so =>
            {
                Property(so, "engineName").stringValue = engine;
                Property(so, "thrustGauge.maxValue").floatValue = GaugeMaxThrust;
            });
        }

        static void Place(GameObject panel, string child, float x, float y, float scale)
        {
            var rect = (RectTransform)Find(panel, child);
            rect.anchoredPosition = new Vector2(x, y);
            rect.localScale = new Vector3(scale, scale, rect.localScale.z);
        }

        public static void UseTacScreen(GameObject aircraft, GameObject screen)
        {
            Edit(OnlyBelow(aircraft, "Cockpit"), so => Property(so, "tacScreenUIPrefab").objectReferenceValue = screen);
        }

        [System.Serializable] class DamageLayer { public string name; }
        [System.Serializable] class DamageLayers { public DamageLayer[] layers; }

        // The display is a line drawing of the jet with one solid shape per damage section over it, all on the same square
        // (tools/draw_displays.py). The game tints a shape by finding the section's part under the image's own name.
        public static GameObject WriteDamageDisplay()
        {
            var layers = JsonUtility.FromJson<DamageLayers>(File.ReadAllText(VarunAirframe.Source + "/display/layers.json")).layers;
            return CopyPrefab("StatusDisplay_Fighter1_PLACEHOLDER.prefab", "baanish_varun_StatusDisplay", root =>
            {
                var display = OnlyOn(root, "StatusDisplay");
                Edit(Image(root.transform), so => Property(so, "m_Sprite").objectReferenceValue = VarunAirframe.ImportSprite("display/outline"));
                var stock = Find(root, "tail").gameObject;
                var shapes = layers.Select(layer =>
                {
                    var shape = Object.Instantiate(stock, stock.transform.parent);
                    shape.name = VarunSections.PartName(layer.name);
                    var rect = (RectTransform)shape.transform;
                    rect.localScale = Vector3.one;
                    rect.sizeDelta = ((RectTransform)root.transform).sizeDelta;
                    rect.anchoredPosition = Vector2.zero;
                    Edit(Image(rect), so => Property(so, "m_Sprite").objectReferenceValue = VarunAirframe.ImportSprite("display/" + layer.name));
                    return shape;
                }).ToArray();
                var stockFire = Find(root, "ENGINE FIRE").gameObject;
                ReplaceInArray(display, "failureIndicators", stockFire, FireLight(stockFire, "LEFT", -1f), FireLight(stockFire, "RIGHT", 1f));
                var stockShapes = new System.Collections.Generic.List<GameObject> { stockFire };
                Edit(display, so =>
                {
                    var list = Property(so, "statusDisplays");
                    for (var i = 0; i < list.arraySize; i++)
                        stockShapes.Add(((Component)list.GetArrayElementAtIndex(i).FindPropertyRelative("partImage").objectReferenceValue).gameObject);
                    list.arraySize = shapes.Length;
                    for (var i = 0; i < shapes.Length; i++)
                    {
                        list.GetArrayElementAtIndex(i).FindPropertyRelative("partImage").objectReferenceValue = Image(shapes[i].transform);
                        list.GetArrayElementAtIndex(i).FindPropertyRelative("redStatusThreshold").floatValue = 30f;
                    }
                });
                foreach (var gone in stockShapes)
                    Object.DestroyImmediate(gone);
            });
        }

        // A red bar over each engine's shape, with its label beside it, clear of the wing.
        static GameObject FireLight(GameObject stock, string side, float x)
        {
            var light = Object.Instantiate(stock, stock.transform.parent);
            light.name = side + " ENGINE FIRE";
            var rect = (RectTransform)light.transform;
            rect.anchoredPosition = new Vector2(x * 13f, -111f);
            rect.sizeDelta = new Vector2(8f, 40f);
            var label = (RectTransform)Find(light, "eng fire");
            label.anchoredPosition = new Vector2(x * 59f, 0f);
            var text = label.GetComponents<Component>().Single(c => c.GetType().Name == "Text");
            Edit(text, so => Property(so, "m_Text").stringValue = side[0] + " ENG FIRE");
            return light;
        }

        public static void UseDamageDisplay(GameObject display)
        {
            Edit(AssetDatabase.LoadMainAssetAtPath(VarunBuild.ParametersPath), so => Property(so, "StatusDisplay").objectReferenceValue = display);
        }

        static GameObject CopyPrefab(string stockFile, string name, System.Action<GameObject> edit)
        {
            var path = VarunBuild.Folder + "/" + name + ".prefab";
            Require(AssetDatabase.CopyAsset(Stock + stockFile, path), $"could not copy {Stock + stockFile}");
            EditPrefab(path, root =>
            {
                root.name = name;
                edit(root);
            });
            Debug.Log(Tag + $"display: {name}");
            return AssetDatabase.LoadAssetAtPath<GameObject>(path);
        }
    }
}
