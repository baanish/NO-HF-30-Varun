// VarunAirframe: reads the exported airframe (unity/Airframe, written by tools/export_airframe.py) into Unity meshes and
// materials. Every mesh belongs to a node, a position and direction in the aircraft's space, and SetMesh refuses a transform
// that isn't on its mesh's node, so a part can't silently draw in the wrong place.
// All materials use the game's own aircraft skin shader, linked from the player's game, with the Varun's own textures.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using static VarunEditor.Authoring;

namespace VarunEditor
{
    public class VarunAirframe
    {
        const string MeshFolder = VarunBuild.Folder + "/Airframe";
        const string SkinShader = "Assets/Blueprinter/_donotship/Shader/Shader Graphs_AircraftSkin_PLACEHOLDER.shader";
        const string Glass = "Assets/Blueprinter/_donotship/Material/fighter1_canopy_PLACEHOLDER.mat";
        const string Optic = "Assets/Blueprinter/_donotship/Material/Glass_Missile_PLACEHOLDER.mat";
        // The Revoker's inner pane, whose shader draws the cracks. Its painted outlines are swapped for a clear texture.
        const string CrackingGlass = "Assets/Blueprinter/_donotship/Material/fighter1_glass_int_PLACEHOLDER.mat";
        const string GlassOutlines = "Texture2D_15033af04b7f42909945f09cd1b851a9";
        // The structure behind the skin, seen through holes and where a section broke off, is the game's own.
        const string Structure = "Assets/Blueprinter/_donotship/Material/aircraft_structure_PLACEHOLDER.mat";

        // Linear base colour, metallic and smoothness (airframe/studio.py).
        static readonly Dictionary<string, (Color Colour, float Metallic, float Smoothness)> Flat = new Dictionary<string, (Color, float, float)>
        {
            { "Frame", (new Color(0.22f, 0.24f, 0.27f), 0.05f, 0.42f) },
            { "Well", (new Color(0.092f, 0.11f, 0.13f), 0.05f, 0.3f) },
            { "Seal", (new Color(0.072f, 0.082f, 0.095f), 0.05f, 0.3f) },
            { "Strut", (new Color(0.44f, 0.45f, 0.46f), 0.05f, 0.47f) },
            { "Chrome", (new Color(0.65f, 0.67f, 0.70f), 0.77f, 0.77f) },
            { "Alloy", (new Color(0.22f, 0.23f, 0.24f), 0.77f, 0.47f) },
            { "Rubber", (new Color(0.021f, 0.024f, 0.029f), 0f, 0.2f) },
            { "Exhaust", (new Color(0.09f, 0.105f, 0.12f), 0.77f, 0.47f) },
            { "Ferrule", (new Color(0.041f, 0.035f, 0.03f), 0.49f, 0.16f) },
            { "Strip", (new Color(0.30f, 0.36f, 0.28f), 0f, 0.3f) },
            { "Distant", (new Color(0.36f, 0.38f, 0.41f), 0.05f, 0.35f) },
        };

        [Serializable] public class Node { public string name; public float[] position, up, forward; }
        [Serializable] internal class Submesh { public string material; public int indexCount, indexOffset; }
        [Serializable] internal class MeshEntry { public string name, node; public int vertexCount, vertexOffset, openOffset; public Submesh[] submeshes; }
        [Serializable] public class Leg { public string name; public float fold, travel, radius; public float[] boxCentre, boxSize; }
        [Serializable] class Mass { public string name; public float[] position; }
        [Serializable] class Travel { public string name; public float angle; }
        [Serializable] class Listing { public Node[] nodes; public MeshEntry[] meshes; public Leg[] legs; public Mass[] massAt; public Travel[] travel; }

        readonly Dictionary<string, Node> nodes;
        readonly Dictionary<string, (Mesh Mesh, string Node, Material[] Materials)> meshes = new Dictionary<string, (Mesh, string, Material[])>();
        readonly Dictionary<string, Vector3> massAt;
        readonly Dictionary<string, float> travel;
        readonly HashSet<string> unused;
        public readonly IReadOnlyDictionary<string, Leg> Legs;
        public readonly Texture2D SkinTexture;
        public readonly Material SkinMaterial;

        public static string Source => Path.GetFullPath(Path.Combine(Application.dataPath, "../Airframe"));

        public VarunAirframe()
        {
            var listing = JsonUtility.FromJson<Listing>(File.ReadAllText(Source + "/varun.json"));
            var bytes = File.ReadAllBytes(Source + "/varun.bin");
            nodes = listing.nodes.ToDictionary(n => n.name);
            massAt = listing.massAt.ToDictionary(m => m.name, m => Vector(m.position));
            travel = listing.travel.ToDictionary(t => t.name, t => t.angle);
            Legs = listing.legs.ToDictionary(l => l.name);

            AssetDatabase.CreateFolder(VarunBuild.Folder, "Airframe");
            SkinTexture = ImportPaint(Source + "/varun_skin.png");
            var materials = WriteMaterials();
            SkinMaterial = materials["Skin"];
            foreach (var entry in listing.meshes)
                meshes[entry.name] = (WriteMesh(entry, bytes), entry.node, entry.submeshes.Select(s => s.material == "Hull" ? null : materials[s.material]).ToArray());
            unused = new HashSet<string>(meshes.Keys);
            Debug.Log(Tag + $"airframe: {meshes.Count} meshes and {materials.Count} materials");
        }

        public Vector3 MassAt(string section) => massAt[section];
        public float Angle(string rig) => travel[rig];
        public bool HasMesh(string name) => meshes.ContainsKey(name);
        // Cracks need the glass unwrapped: an export without that has every corner at one spot.
        public bool GlassIsUnwrapped => meshes["varun_Canopy_glass_inside"].Mesh.uv.Distinct().Skip(1).Any();
        public bool HasNode(string node) => nodes.ContainsKey(node);
        public Vector3 Position(string node) => Vector(nodes[node].position);

        // The prefab's root sits at the origin while it is being edited, so the aircraft's space is world space here.
        public void Place(Transform transform, string node)
        {
            Require(nodes.ContainsKey(node), $"the airframe export has no node {node}");
            transform.SetPositionAndRotation(Position(node), Rotation(node));
        }

        public MeshRenderer SetMesh(Transform target, string name)
        {
            var (mesh, node, materials) = Take(target, name);
            var filter = target.GetComponent<MeshFilter>();
            if (filter == null)
                filter = target.gameObject.AddComponent<MeshFilter>();
            filter.sharedMesh = mesh;
            var renderer = target.GetComponent<MeshRenderer>();
            if (renderer == null)
                renderer = target.gameObject.AddComponent<MeshRenderer>();
            renderer.sharedMaterials = materials;
            return renderer;
        }

        // A new object under parent, on the mesh's own node.
        public MeshRenderer AddMesh(Transform parent, string mesh)
        {
            var added = new GameObject(mesh) { layer = parent.gameObject.layer }.transform;
            added.SetParent(parent, false);
            Place(added, meshes[mesh].Node);
            return SetMesh(added, mesh);
        }

        // A mesh with an open shape. NozzlePetals in the plugin finds it by name and sets how far it is open.
        public SkinnedMeshRenderer AddOpeningMesh(Transform parent, string name)
        {
            var added = new GameObject(name) { layer = parent.gameObject.layer }.transform;
            added.SetParent(parent, false);
            Place(added, meshes[name].Node);
            var (mesh, _, materials) = Take(added, name);
            Require(mesh.blendShapeCount == 1, $"{name} has no open shape");
            var renderer = added.gameObject.AddComponent<SkinnedMeshRenderer>();
            renderer.sharedMesh = mesh;
            renderer.sharedMaterials = materials;
            var bounds = mesh.bounds;
            bounds.Expand(0.3f);
            renderer.localBounds = bounds;
            return renderer;
        }

        public void SetHull(Transform target, string section, MeshCollider collider = null)
        {
            collider ??= target.GetComponent<MeshCollider>();
            Require(collider != null, $"{target.name} has no mesh collider");
            collider.convex = true;
            collider.sharedMesh = Take(target, "varun_Hull_" + section).Mesh;
        }

        public void RequireAllUsed() => Require(unused.Count == 0, "airframe meshes left out of the aircraft: " + string.Join(", ", unused));

        (Mesh Mesh, string Node, Material[] Materials) Take(Transform target, string name)
        {
            Require(meshes.TryGetValue(name, out var found), $"the airframe export has no mesh {name}");
            var off = Vector3.Distance(target.position, Position(found.Node));
            var turned = Quaternion.Angle(target.rotation, Rotation(found.Node));
            Require(off < 0.001f && turned < 0.1f && Vector3.Distance(target.lossyScale, Vector3.one) < 0.001f,
                $"{target.name} is {off} m and {turned} degrees off node {found.Node} at scale {target.lossyScale}, so {name} would draw in the wrong place");
            unused.Remove(name);
            return found;
        }

        Quaternion Rotation(string node) => Quaternion.LookRotation(Vector(nodes[node].forward), Vector(nodes[node].up));

        static Vector3 Vector(float[] v) => new Vector3(v[0], v[1], v[2]);

        internal static Mesh WriteMesh(MeshEntry entry, byte[] bytes)
        {
            var values = new float[entry.vertexCount * 8];
            Buffer.BlockCopy(bytes, entry.vertexOffset, values, 0, values.Length * 4);
            var points = new Vector3[entry.vertexCount];
            var normals = new Vector3[entry.vertexCount];
            var uvs = new Vector2[entry.vertexCount];
            for (var i = 0; i < entry.vertexCount; i++)
            {
                points[i] = new Vector3(values[i * 8], values[i * 8 + 1], values[i * 8 + 2]);
                normals[i] = new Vector3(values[i * 8 + 3], values[i * 8 + 4], values[i * 8 + 5]);
                uvs[i] = new Vector2(values[i * 8 + 6], values[i * 8 + 7]);
            }
            var hull = entry.submeshes[0].material == "Hull";
            var mesh = new Mesh { name = entry.name, vertices = points, subMeshCount = entry.submeshes.Length };
            if (!hull)
            {
                mesh.normals = normals;
                mesh.uv = uvs;
            }
            for (var i = 0; i < entry.submeshes.Length; i++)
            {
                var indices = new int[entry.submeshes[i].indexCount];
                Buffer.BlockCopy(bytes, entry.submeshes[i].indexOffset, indices, 0, indices.Length * 4);
                mesh.SetTriangles(indices, i);
            }
            if (entry.openOffset > 0)
            {
                var moves = new float[entry.vertexCount * 6];
                Buffer.BlockCopy(bytes, entry.openOffset, moves, 0, moves.Length * 4);
                Vector3 Move(int i, int at) => new Vector3(moves[i * 6 + at], moves[i * 6 + at + 1], moves[i * 6 + at + 2]);
                var every = Enumerable.Range(0, entry.vertexCount);
                mesh.AddBlendShapeFrame("open", 100f, every.Select(i => Move(i, 0)).ToArray(), every.Select(i => Move(i, 3)).ToArray(), null);
            }
            mesh.RecalculateBounds();
            if (!hull)
                mesh.RecalculateTangents();
            AssetDatabase.CreateAsset(mesh, $"{MeshFolder}/{entry.name}.asset");
            return mesh;
        }

        // The game draws its damage shapes with an additive material, so their black has to stay black where the alpha is zero.
        public static Sprite ImportSprite(string drawing)
        {
            var path = MeshFolder + "/varun_" + drawing.Replace('/', '_') + ".png";
            File.Copy(Source + "/" + drawing + ".png", Path.GetFullPath(Path.Combine(Application.dataPath, "..", path)), true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.textureType = TextureImporterType.Sprite;
            importer.spriteImportMode = SpriteImportMode.Single;
            importer.alphaIsTransparency = false;
            importer.mipmapEnabled = true;
            importer.wrapMode = TextureWrapMode.Clamp;
            importer.SaveAndReimport();
            var sprite = AssetDatabase.LoadAssetAtPath<Sprite>(path);
            Require(sprite != null, $"{path} did not import as a sprite");
            return sprite;
        }

        public static Texture2D ImportPaint(string source, bool linear = false, bool alpha = false, bool normal = false, int width = 4096)
        {
            var path = MeshFolder + "/" + Path.GetFileName(source);
            File.Copy(source, Path.GetFullPath(Path.Combine(Application.dataPath, "..", path)), true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.maxTextureSize = width;
            importer.textureType = normal ? TextureImporterType.NormalMap : TextureImporterType.Default;
            importer.sRGBTexture = !linear && !normal;
            importer.alphaSource = alpha ? TextureImporterAlphaSource.FromInput : TextureImporterAlphaSource.None;
            importer.mipmapEnabled = true;
            importer.wrapMode = TextureWrapMode.Clamp;
            importer.anisoLevel = 8;
            importer.SaveAndReimport();
            var texture = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            Require(texture != null && texture.width == width, $"{source} did not import at {width} pixels");
            return texture;
        }

        // The skin shader multiplies the livery by the damage colour as hit points fall, and opens a hole where
        // (1 - hit points / 100) * (alpha - 0.52) + 0.02 drops below zero.
        static Texture2D ImportDamage(string file, TextureImporterType type)
        {
            var path = MeshFolder + "/" + file;
            File.Copy(Source + "/" + file, Path.GetFullPath(Path.Combine(Application.dataPath, "..", path)), true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.textureType = type;
            importer.alphaSource = type == TextureImporterType.Default ? TextureImporterAlphaSource.FromInput : TextureImporterAlphaSource.None;
            importer.wrapMode = TextureWrapMode.Clamp;
            importer.anisoLevel = 8;
            importer.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        // The burnt lining behind holes and broken ends repeats across each part.
        static Texture2D ImportScorch()
        {
            var path = MeshFolder + "/varun_scorch.png";
            File.Copy(Source + "/varun_scorch.png", Path.GetFullPath(Path.Combine(Application.dataPath, "..", path)), true);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.alphaSource = TextureImporterAlphaSource.None;
            importer.wrapMode = TextureWrapMode.Repeat;
            importer.anisoLevel = 8;
            importer.SaveAndReimport();
            var texture = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            Require(texture != null && texture.width == 1024, "varun_scorch.png did not import at 1024 pixels");
            return texture;
        }

        Dictionary<string, Material> WriteMaterials()
        {
            var shader = AssetDatabase.LoadAssetAtPath<Shader>(SkinShader);
            var glass = AssetDatabase.LoadAssetAtPath<Material>(Glass);
            Require(shader != null && glass != null, $"no {SkinShader} or no {Glass}");
            var white = WriteTexture("varun_ao", Color.white, true);
            // Compressed normal maps keep x in alpha and y in green.
            var straight = WriteTexture("varun_normal", new Color(1f, 0.5f, 1f, 0.5f), true);
            var burnt = WriteTexture("varun_damage", new Color(0.17f, 0.15f, 0.14f, 0.85f), false);

            Material Write(string name, Texture2D colour, Texture2D normal, Texture2D metal)
            {
                var material = new Material(shader) { name = "varun_" + name };
                // The shader reads metal from red and smoothness from alpha.
                var maps = new Dictionary<string, Texture2D>
                {
                    { "_Basecolor", colour }, { "_Livery", colour }, { "_AO", white }, { "_Normal", normal }, { "_NormalDmg", straight }, { "_BasecolorDmg", burnt },
                    { "_Metallic", metal },
                };
                foreach (var map in maps)
                {
                    Require(material.HasProperty(map.Key), $"the aircraft skin shader has no {map.Key}; the game changed");
                    material.SetTexture(map.Key, map.Value);
                }
                material.SetFloat("_HitPoints", 100f);
                material.SetFloat("_Glossiness", 0f);
                AssetDatabase.CreateAsset(material, $"{MeshFolder}/varun_{name}.mat");
                return material;
            }

            Texture2D Metal(string name, float metallic, float smoothness) =>
                WriteTexture($"varun_{name}_metal", new Color(metallic, metallic, metallic, smoothness), true);

            var written = Flat.ToDictionary(f => f.Key, f => Write(f.Key, WriteTexture($"varun_{f.Key}_colour", f.Value.Colour.gamma, false), straight, Metal(f.Key, f.Value.Metallic, f.Value.Smoothness)));
            written["Skin"] = Write("Skin", SkinTexture, ImportPaint(Source + "/varun_skin_n.png", normal: true),
                ImportPaint(Source + "/varun_skin_metal.png", linear: true, alpha: true, width: 1024));
            written["Skin"].SetTexture("_BasecolorDmg", ImportDamage("varun_damage.png", TextureImporterType.Default));
            written["Skin"].SetTexture("_NormalDmg", ImportDamage("varun_damage_n.png", TextureImporterType.NormalMap));
            var scorch = ImportScorch();
            written["Scorch"] = Write("Scorch", scorch, straight, Metal("Scorch", 0.055f, 0.47f));
            written["OutletJoint"] = Write("OutletJoint", scorch, straight, Metal("OutletJoint", 0.58f, 0.08f));
            written["Hardware"] = Write("Hardware",
                ImportPaint(Source + "/varun_hardware.png", width: 1024),
                ImportPaint(Source + "/varun_hardware_n.png", normal: true, width: 1024),
                ImportPaint(Source + "/varun_hardware_metal.png", linear: true, alpha: true, width: 1024));
            written["Pod"] = Write("Pod",
                ImportPaint(Source + "/varun_pod.png", width: 1024),
                ImportPaint(Source + "/varun_pod_n.png", normal: true, width: 1024),
                ImportPaint(Source + "/varun_pod_metal.png", linear: true, alpha: true, width: 1024));
            written["Optic"] = AssetDatabase.LoadAssetAtPath<Material>(Optic);
            Require(written["Optic"] != null, $"no {Optic}");
            Require(glass.HasProperty(GlassOutlines), $"{Glass} has no canopy texture");
            var exterior = new Material(glass) { name = "varun_Glass" };
            exterior.SetTexture(GlassOutlines, WriteTexture("varun_glass_tint", new Color(0.23f, 0.29f, 0.32f, 0f), false));
            AssetDatabase.CreateAsset(exterior, $"{MeshFolder}/varun_Glass.mat");
            written["Glass"] = exterior;
            written["Structure"] = AssetDatabase.LoadAssetAtPath<Material>(Structure);
            Require(written["Structure"] != null, $"no {Structure}");
            return written;
        }

        public static Material WriteCrackingGlass()
        {
            var stock = AssetDatabase.LoadAssetAtPath<Material>(CrackingGlass);
            Require(stock != null && stock.HasProperty("_Cracked_Amount") && stock.HasProperty(GlassOutlines), $"{CrackingGlass} no longer draws cracks");
            var material = new Material(stock) { name = "varun_CrackingGlass" };
            material.SetTexture(GlassOutlines, WriteTexture("varun_glass_clear", Color.clear, false));
            // One texture tile covers 3.55 m of the Varun's glass and 2.15 m of the Revoker's, so this keeps the cracks the same size.
            material.SetVector("_Cracks_Tiling", stock.GetVector("_Cracks_Tiling") * (3.55f / 2.15f));
            AssetDatabase.CreateAsset(material, $"{MeshFolder}/varun_CrackingGlass.mat");
            return material;
        }

        static Texture2D WriteTexture(string name, Color colour, bool linear)
        {
            var texture = new Texture2D(4, 4, TextureFormat.RGBA32, false, linear) { name = name };
            texture.SetPixels(Enumerable.Repeat(colour, 16).ToArray());
            texture.Apply();
            AssetDatabase.CreateAsset(texture, $"{MeshFolder}/{name}.asset");
            return texture;
        }
    }
}
