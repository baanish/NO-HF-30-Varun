// Authoring: the few helpers the Varun's editor scripts share. Game components are found by type name because an editor
// script cannot reference the game's Assembly-CSharp by name, and every missing field or object throws, so a game update
// that renames something stops the build instead of shipping a half-wired aircraft.

using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace VarunEditor
{
    public static class Authoring
    {
        public const string Tag = "[varun] ";

        public static void EditPrefab(string path, Action<GameObject> edit)
        {
            var root = PrefabUtility.LoadPrefabContents(path);
            try
            {
                var brokenBefore = BrokenReferences(root);
                edit(root);
                var broken = BrokenReferences(root);
                foreach (var stock in broken.Intersect(brokenBefore))
                    Debug.Log(Tag + $"WARNING: the import lacks what {root.name} links to at {stock}");
                broken.ExceptWith(brokenBefore);
                Require(broken.Count == 0, $"{path} has references to deleted objects: {string.Join(", ", broken)}");
                Require(PrefabUtility.SaveAsPrefabAsset(root, path) != null, $"could not save {path}");
            }
            finally
            {
                PrefabUtility.UnloadPrefabContents(root);
            }
        }

        public static Transform Find(GameObject root, string path)
        {
            var found = root.transform.Find(path);
            Require(found != null, $"{root.name} has no {path}");
            return found;
        }

        public static Component OnlyOn(GameObject owner, string type)
        {
            var found = owner.GetComponents<Component>().Where(c => c != null && c.GetType().Name == type).ToList();
            Require(found.Count == 1, $"{owner.name} has {found.Count} {type}, expected 1");
            return found[0];
        }

        public static Component OnlyBelow(GameObject root, string type)
        {
            var found = root.GetComponentsInChildren<Component>(true).Where(c => c != null && c.GetType().Name == type).ToList();
            Require(found.Count == 1, $"{root.name} holds {found.Count} {type}, expected 1");
            return found[0];
        }

        public static T CopyComponent<T>(T source, GameObject target) where T : Component
        {
            var copy = (T)target.AddComponent(source.GetType());
            EditorUtility.CopySerialized(source, copy);
            return copy;
        }

        public static SerializedProperty Property(SerializedObject so, string path)
        {
            var property = so.FindProperty(path);
            Require(property != null, $"{so.targetObject.GetType().Name} has no field {path}; the game changed");
            return property;
        }

        public static void Edit(Object target, Action<SerializedObject> edit)
        {
            var so = new SerializedObject(target);
            edit(so);
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        public static void SetReferences(SerializedProperty array, params Object[] values)
        {
            array.arraySize = values.Length;
            for (var i = 0; i < values.Length; i++)
                array.GetArrayElementAtIndex(i).objectReferenceValue = values[i];
        }

        // Swaps the one entry that is the stock single engine's object for the left and right engines' objects.
        public static void ReplaceInArray(Component owner, string path, Object stock, params Object[] pair)
        {
            Edit(owner, so =>
            {
                var array = Property(so, path);
                var values = Enumerable.Range(0, array.arraySize).Select(i => array.GetArrayElementAtIndex(i).objectReferenceValue).ToList();
                Require(values.Count(v => v == stock) == 1, $"{owner.GetType().Name}.{path} does not hold {stock.name} once");
                SetReferences(array, values.SelectMany(v => v == stock ? pair : new[] { v }).ToArray());
            });
        }

        public static void Require(bool condition, string message)
        {
            if (!condition)
                throw new InvalidOperationException(Tag + message);
        }

        static HashSet<string> BrokenReferences(GameObject root)
        {
            var broken = new HashSet<string>();
            foreach (var component in root.GetComponentsInChildren<Component>(true).Where(c => c != null))
            {
                var property = new SerializedObject(component).GetIterator();
                while (property.Next(true))
                {
                    if (property.propertyType == SerializedPropertyType.ObjectReference && property.objectReferenceValue == null && property.objectReferenceInstanceIDValue != 0)
                        broken.Add($"{AnimationUtility.CalculateTransformPath(component.transform, root.transform)}:{component.GetType().Name}.{property.propertyPath}");
                }
            }
            return broken;
        }
    }
}
