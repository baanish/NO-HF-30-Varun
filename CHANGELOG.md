# Changelog

## 0.1.2 (pre-release)

- Rewrote the briefings for First Flight and Hyperion Strike.

## 0.1.1 (pre-release)

### Mission

- Added a built-in mission, **HF-30 Varun - Hyperion Strike**, for single player and multiplayer. PALA strikes Hogshead Airbase from the moving Hyperion, and BDF defends the base and tries to sink the ship. It appears under Missions in the game's mission list, with nothing to copy.
- Added an on/off setting for it, **Missions > HF-30 Varun - Hyperion Strike**, which hides it from the list.
- Fixed PALA not receiving Varuns in custom missions where a Modify Factory outcome had the Varun selected but Production Type unticked.

### Engines and price

- Raised thrust from 72 to 100 kN dry and from 108 to 150 kN with afterburner, both engines combined. Fuel burn per kN is the same, so full power empties the tanks faster than in 0.1.0.
- With eight AGM-68, 12 Kingpins, two Scythes, both targeting pods, the conformal tank and full fuel (13.4 t, above the 12 t limit), it reaches about Mach 1.04 at 100 ft. The same load topped out at Mach 0.90 in 0.1.0.
- With no weapons, it reaches about 1,650 km/h at sea level (was 1,390) and 1,910 km/h at 10 km (was 1,820), and climbs from 1 to 9 km in 38 seconds (was 50).
- Made the engines and afterburner louder.
- Raised the price from $40M to $45M.

### Model and paint

- Repainted all six liveries with new panel lines and light wear. The wing panel lines now follow the sweep of the wing, and the spine panel behind the canopy loses its vent slots.
- Added a wide painted bow and sill to the canopy.
- Gave both targeting pods new heads with recessed lenses.
- Rebuilt the insides of the nozzles, refinished the petals, and widened the afterburner flame to fill them.
- Reshaped the tail block between the nozzles.
- Remodelled the wheels.
- Tucked the tail hook inside a longer fairing.
- Custom liveries made for 0.1.0 still fit, but wing panel lines painted on them sit about 40 cm off the new grooves. Plain paint and markings aren't affected.

## 0.1.0 (pre-release)

First release, for Nuclear Option 0.35.4.

- Adds the HF-30 Varun, a light twin-engine naval strike fighter with its own model, cockpit, sounds and six liveries.
- Four wing pylons, two wingtip missile rails (each can carry one stock Eyeball Mk.II), a centreline pylon (supports Kingpin x12), and a station under the right intake for either a twin 20 mm gun or a second targeting pod.
- Five loadout presets, with Naval strike as the default.
- Optional support for Armory 0.8.0 or later (the SAAM-18 Karambit and AGK-4 Lance only appear when it is installed).
- Optional conformal fuel tank along the spine.
- Takes off from the Hyperion and lands on its wires.
- Wings, fin, nose, tail and both engines can each be shot off separately.
- By default, PALA receives one Varun for every two Compasses across its starting reserve and factory deliveries. The host can turn this off starting from the next mission load, and missions that set their own Varuns are unaffected.
- Separate practice mission download: HF-30 Varun - First Flight.
