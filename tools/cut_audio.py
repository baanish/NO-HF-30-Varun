# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["numpy", "scipy", "soundfile", "imageio-ffmpeg"]
# ///
"""Cut the licensed recordings listed in unity/Audio/CREDITS.md. Run with uv run tools/cut_audio.py INPUT_DIR OUTPUT_DIR."""

from functools import partial
from pathlib import Path
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from scipy import signal
from scipy.ndimage import median_filter, uniform_filter1d
import soundfile as sf

RATE = 48000
OUT = 32000


def decode(path):
    data = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(path),
                                    "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"])
    return np.frombuffer(data, "<f4")


def cut(recording, start, seconds, speed=100):
    return signal.resample_poly(recording[round(start * RATE):round((start + seconds) * RATE)], 200, 3 * speed)


def shape(x, curve):
    f = np.fft.rfftfreq(len(x), 1 / OUT)
    hz, db = np.array(curve).T
    gain = np.interp(np.log(np.maximum(1, f)), np.log(hz), db)
    return np.fft.irfft(np.fft.rfft(x) * 10 ** (gain / 20), len(x))


def loop(x, curve, turbine=None):
    _, _, z = signal.stft(x, fs=OUT, nperseg=4096, noverlap=3072)
    level = np.abs(z).mean(axis=1)
    floor = median_filter(level, 29)
    z *= np.minimum(1, 1.6 * floor / np.maximum(level, 1e-9))[:, None]
    slow = uniform_filter1d(np.abs(z), 37, axis=1)
    z *= np.clip(np.abs(z).mean(axis=1, keepdims=True) / np.maximum(slow, 1e-9), 0.4, 2.5)
    _, y = signal.istft(z, fs=OUT, nperseg=4096, noverlap=3072)
    bed = shape(y[:len(x)], curve)
    if turbine:
        hz, level = turbine
        note = shape(x, [(hz * .8, -60), (hz, 0), (hz * 1.2, -60)])
        bed += note * (level * np.std(bed) / np.std(note))
    return crossfade(bed)


def crossfade(y):
    n = OUT * 3 // 4
    angle = np.linspace(0, np.pi / 2, n)
    y[:n] = y[-n:] * np.cos(angle) + y[:n] * np.sin(angle)
    return y[:-n]


def burst(x, envelope):
    return x * np.interp(np.arange(len(x)) / OUT, *np.array(envelope).T, right=0)


def peak(x):
    return np.max(np.abs(signal.resample_poly(x, 4, 1)))


def write(folder, name, x, rms_db, ceiling=-2, *, stereo=False):
    x = x * min(10 ** (rms_db / 20) / np.std(x), 10 ** (ceiling / 20) / peak(x))
    path = folder / f"varun_{name}.wav"
    sf.write(path, np.column_stack((x, x)) if stereo else x, OUT, subtype="PCM_16")
    print(f"{name:22s} {len(x) / OUT:5.2f}s  {20*np.log10(np.std(x)):6.2f} dB RMS  {20*np.log10(peak(x)):6.2f} dBTP")


write_engine = partial(write, stereo=True)


def afterburners(eagle, jet, out):
    strike = shape(cut(jet, 303.51, .16), [(18, -40), (80, 22), (180, 17), (350, 10), (750, 1), (2200, 0), (6800, -6), (12000, -20)])
    pressure = shape(cut(eagle, 82.38, .55, 50), [(18, -50), (52, 6), (95, 4), (240, 0), (600, -9), (2200, -42)])
    surge = shape(cut(eagle, 84.18, .55, 50), [(30, -28), (100, 0), (350, 3), (920, 0), (3100, -15), (7000, -40)])
    light = burst(pressure / np.std(pressure), [(0, 0), (.014, .9), (.04, 1), (.14, .94), (.26, .48), (.56, .16), (.9, 0)])
    light[:len(strike)] += burst(strike / np.std(strike), [(0, 0), (.006, 1.34), (.03, 1.2), (.065, .76), (.145, 0)])
    light += burst(surge / np.std(surge), [(0, 0), (.075, .32), (.2, .56), (.36, .48), (.64, .28), (1.08, 0)])
    write_engine(out, "light", np.tanh(light * .44), -15, -3)

    body = [(15, -42), (38, 0), (72, 5), (130, 4), (210, 4), (400, 4), (900, 0), (2200, -14), (6500, -30)]
    edge = [(190, -60), (520, -16), (1150, 0), (1900, -2), (3800, -9), (8500, -25), (13000, -50)]
    cabin = [(35, 5), (90, 3), (190, 0), (430, -2), (1000, -7), (2300, -14), (4700, -24), (8000, -40)]
    far = [(40, 0), (110, -1), (370, 3), (850, 0), (1600, -2), (4700, -14)]
    for side, start, duration in [("L", 104.3, 7.7), ("R", 112.3, 7.9)]:
        take = cut(eagle, start, duration, 54)
        bass = shape(take, body)
        crackle = shape(take, edge)
        attack = uniform_filter1d(crackle**2, OUT // 160) / np.mean(crackle**2)
        tears = np.maximum(attack - 1, 0)
        shudder = uniform_filter1d(tears, OUT // 12)
        roar = crossfade(bass * (1 + .9 * shudder) + crackle * (.38 + 1.45 * tears))
        write_engine(out, "reheat_" + side, np.tanh(.32 * roar / np.std(roar)), -13.5, -3)
        inside = crossfade(shape(bass, cabin) * (1 + 2.4 * shudder))
        write_engine(out, "reheat_inside_" + side, np.tanh(.26 * inside / np.std(inside)), -15)
        write_engine(out, "reheat_far_" + side, shape(roar, far), -17, -3)


def engines(jet, out):
    fan = [(20, -42), (55, 14), (130, 13), (300, 7), (730, 7), (1100, 4), (2800, -4), (5800, -7), (8200, -28)]
    hiss = [(100, -60), (380, -20), (1700, 1), (3800, 0), (6000, -8), (8000, -35)]
    dry = [(20, -34), (60, 24), (85, 22), (125, 15), (320, 8), (660, 3), (1700, -1), (3800, -8), (9000, -19), (14500, -50)]
    cabin = [(25, -25), (55, 3), (95, -3), (180, -5), (320, -2), (530, 3), (800, -5), (1250, -9), (2400, -10), (5100, -23)]
    far = [(40, -30), (90, 0), (450, 0), (1600, -8), (4200, -32)]
    for side, hold, speed in [("L", 71, 40), ("R", 89, 41)]:
        whine = loop(cut(jet, hold, 6.9, speed), fan, (1793 * speed / 100, .17))
        write_engine(out, "spool_" + side, whine, -23)
        write_engine(out, "spool_inside_" + side, shape(whine, cabin), -27)
        write_engine(out, "intake_" + side, loop(cut(jet, hold + 7, 7.4, 64), hiss), -28)
    low = loop(cut(jet, 219, 10, 55), dry)
    high = loop(cut(jet, 284.4, 7.4, 52), dry)
    air = loop(cut(jet, 145, 12, 70), [(25, -35), (72, 19), (115, 13), (300, 13), (1400, 7), (3700, -6), (10000, -14)], (1255, .12))
    write_engine(out, "exhaust_low", low, -16)
    write_engine(out, "exhaust_high", high, -14.5)
    write_engine(out, "exhaust_far", shape(high, far), -16)
    write_engine(out, "air", air, -14.5, -1)
    write_engine(out, "air_inside", shape(air, cabin), -14.5, -.8)
    front = loop(cut(jet, 175, 13.9, 108), [(70, -30), (320, 9), (900, 3), (2900, 0), (7000, -6), (13000, -20)])
    write_engine(out, "front", front, -20)
    write_engine(out, "front_far", shape(front, far), -19)


def gun(src, out, bolt):
    rifle = decode(src / "rifle.mp3")
    crack = [(40, -40), (105, -6), (215, 2), (600, -1), (2200, 4), (4800, 1), (11000, -13)]
    takes = [.042, .295, .553, .782, 1.078, 1.475, 1.7, 2.152]
    first = shape(cut(rifle, takes[1], .13), crack)
    write(out, "gun_start", burst(first, [(0, 0), (.002, 1), (.016, .95), (.042, .31), (.12, 0)]), -22, -9)

    interval = OUT * 60 // 1500
    cycle = np.zeros(64 * interval)
    rng = np.random.default_rng(20)
    for i, take in enumerate(np.concatenate([rng.permutation(takes) for _ in range(8)])):
        speed = (97 if i % 2 == 0 else 105) + rng.integers(-2, 3)
        shot = shape(cut(rifle, take, .085, speed), crack)
        shot = burst(shot, [(0, 0), (.002, 1), (.011, .92), (.026, .42), (.075, 0)])
        indices = (i * interval + np.arange(len(shot))) % len(cycle)
        cycle[indices] += shot / np.std(shot)
    write(out, "gun_sustained", cycle, -18, -7)

    tail = shape(cut(rifle, 2.17, .76, 112), crack)
    latch = cut(bolt, 11.242, .26, 88)
    tail[:len(latch)] += latch * .6
    write(out, "gun_end", burst(tail, [(0, 0), (.003, 1), (.055, .7), (.24, .31), (.65, 0)]), -28, -10)


def airframe(src, out, jet, bolt):
    wash = loop(cut(jet, 192, 14.3, 116), [(45, -50), (135, 13), (310, 17), (710, 3), (1800, -12), (4800, -9), (9000, -27)])
    write(out, "airbrake", wash, -20)

    ramp = decode(src / "ramp.mp3")
    motor = [(35, -50), (85, -10), (250, 0), (600, 3), (1500, 0), (5200, -9), (9600, -25)]
    travel = shape(cut(ramp, 2.79, 4.52, 106), motor)
    write(out, "gear_fold", burst(travel, [(0, 0), (.045, 1), (1.6, .95), (2.5, .68), (4.08, .66), (4.25, 0)]), -17)

    stop = shape(cut(ramp, 10.41, .88, 113), [(30, -30), (150, 0), (460, 3), (2500, 1), (9000, -9)])
    snap = cut(bolt, 6.94, .51, 85)
    stop[:len(snap)] += snap * 1.45
    write(out, "gear_lock", burst(stop, [(0, 0), (.015, 1), (.24, 1), (.42, .38), (.76, 0)]), -18)

    release = cut(jet, 313.4, 1.35, 92)
    bang = shape(release, [(24, -30), (100, 17), (240, 14), (650, 4), (2400, -3), (7200, -12)])
    eject = burst(bang, [(0, 0), (.012, 1), (.07, .88), (.24, .26), (.52, .08), (1.4, 0)])
    pin = cut(bolt, 9.55, .46, 123)
    eject[:len(pin)] += pin * .68
    write(out, "canopy_eject", eject, -23, -6)


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    output.mkdir(exist_ok=True, parents=True)
    recording = decode(source / "test.mp4")
    bolt = decode(source / "bolt.mp3")
    engines(recording, output)
    afterburners(decode(source / "eagle.mp4"), recording, output)
    airframe(source, output, recording, bolt)
    gun(source, output, bolt)
