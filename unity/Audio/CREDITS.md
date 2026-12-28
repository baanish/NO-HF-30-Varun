# HF-30 Varun sounds

The clips are edits of the recordings below, not audio from Nuclear Option or another mod. Each WAV is 32 kHz, 16-bit PCM. The game's 3D engine sources sum the channels of stock stereo recordings. The engine and afterburner WAVs carry the same samples in both channels to match that gain. Airframe and gun clips are mono. To cut them again, put the source files in one directory and run `uv run tools/cut_audio.py INPUT_DIR unity/Audio` from the repo root.

## Engine

[177th Fighter Wing gas turbine engine testing](https://www.dvidshub.net/video/512154/177th-fighter-wing-gas-turbine-engine-testing), Master Sgt. Andrew Moseley, New Jersey Air National Guard, 31 January 2017, VIRIN 170131-Z-YH452-001. [Public domain](https://www.dvidshub.net/about/copyright). The appearance of U.S. Department of War (DoW) visual information does not imply or constitute DoW endorsement.

Use the page's 1024x576 MP4 (`DOD_104123382-1024x576-1769k.mp4`) as `test.mp4`. The recording is an F110 on a stationary test stand, not the Varun's fictional engines. The cuts suppress narrow tones except for a little of the original turbine note. Each loop has a 0.75 s crossfade.

| Files, omitting `varun_` and `.wav` | Source in the test recording |
| --- | --- |
| `spool_L`, `spool_inside_L`, `spool_R`, `spool_inside_R` | Dry hold at 71 and 89 s, slowed to 40% and 41% for the game's RPM sweep. The cockpit cut softens the top end. |
| `intake_L`, `intake_R` | High frequencies of the dry hold at 78 and 96 s. |
| `air`, `air_inside`, `front`, `front_far` | Turbine airflow at 145 s slowed to 70%, and intake wash at 175 s, filtered for the cockpit and distance. |
| `exhaust_low`, `exhaust_high`, `exhaust_far` | Dry hold at 219 s and the first full-power hold at 284.4 s, slowed to 55% and 52%. |

## Afterburner

[Strike Eagle Afterburner Run](https://www.dvidshub.net/video/833680/strike-eagle-afterburner-run), Senior Airman John Ennis, 48th Fighter Wing, 2 March 2022, VIRIN 220302-F-WN564-174. [Public domain](https://www.dvidshub.net/about/copyright). Use the page's MP4 (`DOD_108845859.mp4`) as `eagle.mp4`. The appearance of U.S. Department of Defense (DoD) visual information does not imply or constitute DoD endorsement.

`varun_light.wav` starts with a filtered 145 ms strike from the F110 test at 303.51 s. It fades into the F-15E pressure rise at 82.38 s and exhaust surge at 84.18 s, both at half speed. It plays once as each burner lights.

`varun_reheat_L.wav` and `varun_reheat_R.wav` use separate cuts of the stationary F-15E at 104.3 s and 112.3 s. Slowing both to 54% brings the exhaust rumble down in pitch. The cuts accentuate brief midrange crackles in the recording. `varun_reheat_inside_L.wav` and `varun_reheat_inside_R.wav` use those same bursts to bring up the low rumble instead. `varun_reheat_far_L.wav` and `varun_reheat_far_R.wav` carry the low midrange at a distance. Each loop has a 0.75 s crossfade.

## Airframe

Two [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) recordings from Freesound, using their high-quality MP3 previews:

* `ramp.mp3`: [Motors_Hydraulic_Handycap_Ramp](https://freesound.org/people/SoundsofTheMachine/sounds/784981/) by SoundsofTheMachine.
* `bolt.mp3`: [METAL SFX & FOLEY, Metal slide, clunk and clink (door bolt).wav](https://freesound.org/people/Alexbuk/sounds/391794/) by Alexbuk.

| File | Source |
| --- | --- |
| `varun_gear_fold.wav` | Ramp drive at 2.79 s, with motor rumble filtered out. The game stops travel as each leg locks. |
| `varun_gear_lock.wav` | Ramp end stop at 10.41 s and a bolt snap at 6.94 s. |
| `varun_canopy_eject.wav` | Bolt release at 9.55 s over a short burst cut from the public-domain engine recording at 313.4 s. Jettison only, not hinge travel. |
| `varun_airbrake.wav` | Filtered air noise from the same engine recording at 192 s. The game changes pitch with airspeed. |

## Twin 20 mm gun

`rifle.mp3` is the [high-quality preview](https://cdn.freesound.org/previews/238/238916_71257-hq.mp3) of [Rifle Shooting](https://freesound.org/people/qubodup/sounds/238916/) by qubodup, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The release also uses Alexbuk's `bolt.mp3` above. These are edited effects, not a recording of a 20 mm gun.

| File | Source |
| --- | --- |
| `varun_gun_start.wav` | One short report at 0.295 s. |
| `varun_gun_sustained.wav` | Eight reports from the first 2.24 s, reordered with alternating pitch for the barrels. The loop holds 64 shots at 25 shots per second. |
| `varun_gun_end.wav` | Fading report at 2.17 s with the bolt catch at 11.242 s. |
