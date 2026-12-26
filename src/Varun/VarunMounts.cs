using UnityEngine;

namespace Varun;

static class VarunMounts
{
    const string Eyeball = "baanish_varun_eyeball_mk2_single";
    public const string StockKingpin = "Rocket2_4Podx3";
    public const string Kingpin = "baanish_varun_kingpin_12";

    public static void AddMounts(Encyclopedia encyclopedia)
    {
        if (!Encyclopedia.Lookup.TryGetValue(VarunPlugin.AircraftKey, out var jet)) return;
        var sets = jet.unitPrefab.GetComponentInChildren<WeaponManager>(true).hardpointSets;
        AddEyeball(encyclopedia, sets[3]);
        var options = sets[0].weaponOptions;
        var index = options.FindIndex(m => m != null && m.jsonKey == StockKingpin);
        if (index < 0) return;
        if (!Encyclopedia.WeaponLookup.TryGetValue(Kingpin, out var rack))
        {
            rack = Clone(options[index], Kingpin, options[index].prefab);
            var pylon = rack.prefab.transform.Find("pylon");
            pylon.localPosition = new Vector3(0f, -0.102f, 0.1f);
            pylon.localScale = new Vector3(1f, 1f, pylon.localScale.z);
            foreach (Transform pod in pylon)
            {
                var seat = pod.localPosition;
                pod.localScale = new Vector3(1f, 1f, pod.localScale.z);
                pod.localPosition = seat.x == 0f ? new Vector3(0f, -0.373f, seat.z)
                    : new Vector3(Mathf.Sign(seat.x) * 0.198f, -0.162f, seat.z);
            }
            foreach (var rocket in rack.prefab.GetComponentsInChildren<MountedMissile>(true))
                MissileRails.Length(rocket) = 7.2f;
            Register(encyclopedia, rack);
        }
        options[index] = rack;
    }

    static void AddEyeball(Encyclopedia encyclopedia, HardpointSet tips)
    {
        if (!Encyclopedia.WeaponLookup.TryGetValue(Eyeball, out var single))
        {
            if (!Encyclopedia.WeaponLookup.TryGetValue("AGM_scanner1_double_compact", out var pair)) return;
            single = Clone(pair, Eyeball, pair.prefab.GetComponentInChildren<MountedMissile>().gameObject);
            single.prefab.transform.localPosition = Vector3.down * 0.24f;
            single.ammo = 1;
            single.emptyCost = single.emptyMass = single.emptyDrag = single.emptyRCS = 0f;
            single.drag = pair.GetDragPerRound();
            single.RCS = pair.GetRCSPerRound();
            Register(encyclopedia, single);
        }
        if (!tips.weaponOptions.Contains(single)) tips.weaponOptions.Add(single);
    }

    static WeaponMount Clone(WeaponMount stock, string key, GameObject prefab)
    {
        var holder = new GameObject(key);
        holder.SetActive(false);
        Object.DontDestroyOnLoad(holder);
        var mount = Object.Instantiate(stock);
        mount.name = mount.jsonKey = key;
        mount.prefab = Object.Instantiate(prefab, holder.transform);
        return mount;
    }

    static void Register(Encyclopedia encyclopedia, WeaponMount mount)
    {
        mount.Initialize();
        encyclopedia.weaponMounts.Add(mount);
        Encyclopedia.WeaponLookup.Add(mount.jsonKey, mount);
        ((INetworkDefinition)mount).LookupIndex = encyclopedia.IndexLookup.Count;
        encyclopedia.IndexLookup.Add(mount);
    }
}
