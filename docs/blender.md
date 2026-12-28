# HF-30 Varun

This page covers the Blender airframe for the HF-30 Varun, a small twin-engine carrier fighter for Nuclear Option (see [BUILD.md](../BUILD.md) for the game mod). The mesh, panel map and paint are all original, so no game assets are required to rebuild them.

## Inspect the model

Open the repository copy, [model/HF-30-Varun.blend](../model/HF-30-Varun.blend), in Blender 5.3 and switch to Material Preview to see Sea Mist with its panel lines. Units are metres, with the aircraft facing -Y and +Z up. Wingspan is 8.70 m (8.996 m with the fixed tip rails), and length from the tip of the radome is 14.146 m to the fuel dump outlet with the hook stowed.

| Frame | Pose |
|---|---|
| 1 | Landing, hook fully extended (65 degrees below level) |
| 12 | Gear down, hook up, large door panels closed |
| 20 | All doors open |
| 34 | Halfway through retraction |
| 60 | Gear and doors stowed |
| 108 | Parked |
| 132 | Canopy open |
| 168 | Foreplanes 35 degrees trailing edge up |
| 192 | Foreplanes 35 degrees trailing edge down |
| 204 | Foreplanes neutral |

Scrubbing the timeline shows how the moving parts need to sequence: the main legs rotate forward and inboard, the nose leg with its twin wheels folds aft through 103.3 degrees from a 6 degree forward rake, and the large covers open before each leg moves and close again at both ends of travel. Because of that cycle, a door driven only by the gear fraction won't work.

## Parts and axes

- `Part_` groups the 24 damage owners. `Engine_L` and `Engine_R` each keep their own rear skin, nozzle and socket, while `Tail` keeps the central strip, beavertail and hook. `Hull` and `LOD1` are hidden collections holding convex collision shapes and simplified distance meshes. The distance meshes leave out the moving gear and share the same livery atlas as the full model; run `python airframe/distance.py` after rebuilding the proxies to refresh the distance UVs in `mapped.npz`.
- To view the conformal tank, enable the `FuelTank` collection in the viewport and render. `airframe/fuel_tank.py` packs it into free atlas space so removing the tank reveals the original spine and grille. In the Unity export, both `Hull_FuelTank_L` and `Hull_FuelTank_R` belong to the single tank on `Fuselage`.
- The hook travels 68 degrees from 3 degrees above level to 65 degrees below. The actuator hatch sits 35 mm ahead of the housing. `Hook_fairing` is fixed to `Part_Tail`, included in `LOD1_Tail`, and shares `Hull_Tail`. Don't wrap a convex hull around the slot: that would close the passage the hook's wire check needs.
- `Mount_` aligns each joint: rotate its `Axis_` child around local X by `travel_deg`, or on a `Slider_` joint translate along local X up to `stroke_m`. Wheel spin has no angular limit.
- `Socket_` marks the cockpit, nozzles and gear reference points. The eight `Socket_Station_` objects mark four wing pylons, two wingtip rails, the centreline and the right intake. The cockpit opening is covered by dark glass, while the cockpit itself is a separate model in `airframe/cockpit.py`. Pylons are part of the airframe, the two tip rails are fixed, and the right intake has gun and targeting pod options.
- The joint between the windscreen and canopy is glass, not a frame. Both the windscreen and canopy have inward-facing glass and rim surfaces 3 mm behind the outer skin so they stay visible from the cockpit with back-face culling. Keep those two surfaces apart, since coplanar glass creates a dark oval in reflections. The fixed `Coaming` hides the back of the instrument panel without extending above the pilot's sightline.
- Internally, the generator uses `(s, y, z)` for distance aft from the nose, starboard offset and height. Blender coordinates are `(-y, s - 7.6, z)`, and Blender `(x, y, z)` maps to Unity `(-x, z, -y)`.

## Rebuild

From the repository root in a fresh Python 3.13 environment:

```sh
python -m pip install -r airframe/requirements.txt
python airframe/generate.py
python airframe/paint.py
blender -b --factory-startup --python-exit-code 1 --python airframe/studio.py -- paint --save-only
```

`generate.py` builds the skin, cuts out the wells and doors, runs the motion and convex separation checks, unwraps the UVs and bakes `airframe/Varun-panels.png`. Blender then packs Sea Mist into the rebuilt copy at `airframe/paint/HF-30-Varun.blend`. Omit `--save-only` if you want review views, or swap `paint` for `lines` (grey with panels) or `grey` (untextured).

To bring a changed airframe into the game mod, export it first and then the cockpit (which places itself from the airframe's nodes):

```sh
uv run tools/export_airframe.py
uv run tools/export_cockpit.py
```

### Redraw the paint

Each JSON file in `airframe/liveries/` describes one finish. You can redraw a single one with a command like `python airframe/paint.py sea_mist`, or redraw all six with `python airframe/paint.py`. After any UV change, redraw all six finishes and rebuild the Blender file, since a texture from another UV layout will not fit.

Running `python airframe/paint.py sea_mist_dark --output airframe/liveries` draws the same design with the grey at 40% linear intensity instead of 60%. Keep this spare copy out of `unity/Airframe/liveries/`: it isn't in the game, and the build stops if it finds it there.

Before writing to `unity/Airframe/liveries/`, the painter checks the access covers against the mesh, applies the finish to fresh paint from each recipe, and writes opaque 4096 x 4096 sRGB PNGs with a 10 pixel colour bleed around each island for mipmaps. `Skin` parts and `Canopy_frame` take paint; `Screen_frame` does not.

### Panel seams and cockpit outline

`python airframe/paint.py` also rebuilds the shared tangent normal map at `unity/Airframe/varun_skin_n.png`. Blender packs it as non-colour data, and Unity uses it on intact `Skin` only.

`airframe/finish.py` shades each paint from the same joints and access covers used for the normal map. The wing spars sweep aft between the ribs at 1.50, 2.80 and 3.97 m. The UV layout is unchanged, so older custom liveries still fit. If a design includes the old straight wing line at 9.43 m, repaint it along the swept joint or it will sit beside the new groove.

`airframe/surface.py` also writes `unity/Airframe/varun_skin_metal.png` at 1024 x 1024. It downsamples metallic and smoothness separately. The alpha channel holds smoothness, not transparency.

`surface_stats.py maps` reports whole-atlas distributions, including padding, at a two-pixel stride. To measure a straight panel joint in a native game screenshot, run `python airframe/surface_stats.py seam frame.png x1 y1 x2 y2` with its endpoints in pixels, keeping the sample clear of markings, other seams and shadows; it compares the darkest point within 3 pixels to the paint 6 to 10 pixels away on both sides.

After a shape change, run `uv run tools/draw_displays.py` to rebuild the cockpit drawings and map icon. The weapon page uses `unity/Airframe/front_profile.png` (seen from the nose, gear up, starboard on the left) and draws the station marks separately. The script prints the scale and zero-height row after trimming.

## Geometry checks

- The full hook reaches 0.854 m below the main tyre plane at level attitude, or 1.501 m below it at 8 degrees nose up with 290 mm of main suspension compression. These are free travel distances, not deck penetration under load.
- `contact.py` checks the hook against the fixed fairing and surrounding skin every 0.1 degree. At 10 degrees nose up and full main compression, `clearance.py` puts the stowed hook 308 mm above the main tyre plane and the fairing 281 mm above that same plane.
- `clearance.py` sweeps both main legs and doors against centreline strips of half-width 211 mm (folded GPO-500) and 229 mm (20 mm pod). This conservative check ignores height and length, and does not check how the mount seats against the belly or how the store separates.
- Each fixed foreplane stub, pin and rubber `CanardSeal` belongs to the adjacent `Cheek` section. The stub ends at 1.354 m from centre, with the seal filling the gap to within 0.3 mm of the blade. The blade starts at 1.360 m, pivots around a horizontal axis 5.5541 m aft of the nose, and carries its hull and LOD1 with it. For trailing edge down, rotate `Axis_Canard_R` positive and `Axis_Canard_L` negative. Both blades are checked through ±35 degrees against the stubs, canopy, fuselage, intake lips and wings.

These are sampled geometry checks only: they do not validate flight physics, deck loads, cable capture, runtime door sequencing or the game importer.

## Review the panel layout

After generating the airframe, run `python airframe/draw_panels.py airframe/lines-review` on Windows with Segoe UI installed. The overview and detail sheets show the line mask and a keyed guide from above, below and the left, using copper to highlight the lines in the guide rather than paint. It also checks the hatch outlines against the projected skin and joints, including verifying that left-only covers do not appear on the right side.

`airframe/panel_plan.py` defines the joints, hatch positions, intended purposes and shade key in aircraft coordinates. Run `python airframe/panels.py` to bake this layout into `airframe/Varun-panels.png`, then rebuild the Blender file to pack the new map.
