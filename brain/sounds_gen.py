#!/usr/bin/env python3
"""Procedural Haunted Soundboard .wav generator (zero external dependencies)."""

import math
import os
import random
import struct
import wave

SAMPLE_RATE = 22050


def write_wav(path: str, samples: list[float]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    peak = max((abs(s) for s in samples), default=1.0)
    scale = 0.9 / max(peak, 1e-6)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for s in samples:
            val = max(-1.0, min(1.0, s * scale))
            frames.extend(struct.pack("<h", int(val * 32767)))
        wf.writeframes(bytes(frames))


def gen_cow_bull() -> list[float]:
    """Copy-on-Write: Angry snorting bull + deep growling MOOOO!"""
    dur = 1.35
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    rng = random.Random(42)
    for i in range(n):
        t = i / SAMPLE_RATE
        # Initial angry nostril snort (0.0 - 0.25s)
        if t < 0.24:
            env = math.sin(math.pi * t / 0.24)
            noise = rng.uniform(-1, 1)
            snort = noise * (0.6 + 0.4 * math.sin(2 * math.pi * 45 * t)) * env * 0.85
            out.append(snort)
            continue

        # Deep angry bull bellow (0.24 - 1.35s)
        tb = t - 0.24
        bdur = dur - 0.24
        # Pitch rises aggressively then drops into a guttural growl
        f0 = 92.0 + 38.0 * math.sin(math.pi * min(tb / 0.55, 1.0)) - 25.0 * (tb / bdur)
        f0 += 6.0 * math.sin(2 * math.pi * 19.0 * tb)  # angry growl flutter
        phase += 2 * math.pi * f0 / SAMPLE_RATE

        # Rich sawtooth-like vocal fold harmonics with bovine formants (~300Hz, ~700Hz)
        sig = 0.0
        for h in range(1, 10):
            hf = h * f0
            formant = math.exp(-((hf - 310.0) / 140.0) ** 2) + 0.7 * math.exp(-((hf - 680.0) / 210.0) ** 2)
            sig += (1.0 / h) * (0.35 + formant) * math.sin(h * phase)

        # Add guttural rasp
        rasp = 0.12 * rng.uniform(-1, 1) * math.sin(2 * math.pi * 32 * tb)
        attack = min(1.0, tb / 0.08)
        release = min(1.0, max(0.0, (bdur - tb) / 0.22))
        out.append((sig + rasp) * attack * release)
    return out


def gen_cat_hiss() -> list[float]:
    """cat command: Spooky black cat meow followed by a sharp hiss."""
    dur = 0.95
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    rng = random.Random(7)
    prev_noise = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        if t < 0.52:
            # Meow pitch contour
            p = t / 0.52
            freq = 540.0 + 290.0 * math.sin(math.pi * p) - 180.0 * (p ** 2)
            phase += 2 * math.pi * freq / SAMPLE_RATE
            env = math.sin(math.pi * p) ** 0.7
            val = (0.7 * math.sin(phase) + 0.35 * math.sin(2 * phase) + 0.2 * math.sin(3 * phase)) * env
            out.append(val)
        else:
            # High-passed cat hiss
            th = (t - 0.52) / (dur - 0.52)
            env = (math.sin(math.pi * th) ** 0.5) * (1.0 - 0.3 * th)
            wn = rng.uniform(-1, 1)
            hp = wn - 0.85 * prev_noise
            prev_noise = wn
            out.append(hp * env * 0.9)
    return out


def gen_theremin_dream() -> list[float]:
    """ls spectral dreaming: Eerie sci-fi theremin shimmer."""
    dur = 0.95
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        freq = 620.0 + 240.0 * math.sin(math.pi * p * 1.4) + 28.0 * math.sin(2 * math.pi * 6.5 * t)
        phase += 2 * math.pi * freq / SAMPLE_RATE
        env = math.sin(math.pi * p)
        val = (0.8 * math.sin(phase) + 0.2 * math.sin(2 * phase + 0.5)) * env
        out.append(val)
    return out


def gen_door_creak() -> list[float]:
    """cd into ghost dir: Creaking haunted wooden door."""
    dur = 0.85
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        # Stick-slip impulse rate slows down as door swings open
        pulse_rate = 38.0 - 24.0 * p + 6.0 * math.sin(2 * math.pi * 3.0 * t)
        phase += 2 * math.pi * pulse_rate / SAMPLE_RATE
        # Sharp wood resonance modulated by stick-slip
        stick = max(0.0, math.sin(phase)) ** 6
        wood = math.sin(2 * math.pi * (420.0 + 180.0 * math.sin(4 * t)) * t)
        wood += 0.5 * math.sin(2 * math.pi * 890.0 * t)
        env = math.sin(math.pi * p)
        out.append(stick * wood * env)
    return out


def gen_ghost_wail() -> list[float]:
    """rm / whiteout tombstone: Eerie descending ghostly wail."""
    dur = 1.15
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = t / dur
        freq = 780.0 * ((1.0 - 0.58 * p) ** 1.2) + 34.0 * math.sin(2 * math.pi * 5.2 * t)
        phase += 2 * math.pi * freq / SAMPLE_RATE
        env = (math.sin(math.pi * p) ** 0.85) * (1.0 - 0.2 * p)
        val = (0.75 * math.sin(phase) + 0.25 * math.sin(1.5 * phase)) * env
        out.append(val)
    return out


def gen_cursed_laugh() -> list[float]:
    """/cursed/ resurrection: Sinister staccato haunted laugh."""
    dur = 1.1
    n = int(SAMPLE_RATE * dur)
    out = []
    phase = 0.0
    syllables = [(0.0, 0.18, 360.0), (0.22, 0.39, 320.0), (0.43, 0.60, 280.0), (0.65, 0.86, 240.0), (0.89, 1.08, 195.0)]
    for i in range(n):
        t = i / SAMPLE_RATE
        val = 0.0
        for s0, s1, fbase in syllables:
            if s0 <= t <= s1:
                p = (t - s0) / (s1 - s0)
                freq = fbase - 40.0 * p + 14.0 * math.sin(2 * math.pi * 22 * t)
                phase += 2 * math.pi * freq / SAMPLE_RATE
                env = math.sin(math.pi * p) ** 0.6
                val = (0.65 * math.sin(phase) + 0.35 * math.sin(2 * phase) + 0.2 * math.sin(3 * phase)) * env
                break
        out.append(val)
    return out


def gen_chmod_alarm() -> list[float]:
    """chmod 777: Psycho horror screech + red-alert klaxon."""
    dur = 1.05
    n = int(SAMPLE_RATE * dur)
    out = []
    p1 = 0.0
    p2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        # 4 sharp dissonant stabs
        stab = (t * 4.0) % 1.0
        env = math.exp(-stab * 5.0) if stab < 0.85 else 0.0
        f1 = 1180.0 + 40.0 * math.sin(2 * math.pi * 12 * t)
        f2 = 1255.0  # minor second dissonance!
        p1 += 2 * math.pi * f1 / SAMPLE_RATE
        p2 += 2 * math.pi * f2 / SAMPLE_RATE
        sig = (math.sin(p1) + 0.9 * math.sin(p2) + 0.4 * math.sin(2 * p1)) * env
        out.append(sig)
    return out


def gen_summon_gong() -> list[float]:
    """Write-to-Summon triage: Deep resonant summoning gong."""
    dur = 1.4
    n = int(SAMPLE_RATE * dur)
    out = []
    ratios = [1.0, 1.41, 1.73, 2.24, 2.83, 3.61]
    base = 110.0
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-t * 2.4) * min(1.0, t / 0.015)
        sig = sum((1.0 / (k + 1)) * math.sin(2 * math.pi * base * r * t) for k, r in enumerate(ratios))
        out.append(sig * env)
    return out


def gen_posix_click() -> list[float]:
    """Deterministic POSIX cache hit: Crisp mechanical relay click."""
    dur = 0.09
    n = int(SAMPLE_RATE * dur)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-t * 75.0)
        sig = (math.sin(2 * math.pi * 1600 * t) + 0.5 * math.sin(2 * math.pi * 3400 * t)) * env
        out.append(sig)
    return out


GENERATORS = {
    "cow_bull": gen_cow_bull,
    "cat_hiss": gen_cat_hiss,
    "theremin_dream": gen_theremin_dream,
    "door_creak": gen_door_creak,
    "ghost_wail": gen_ghost_wail,
    "cursed_laugh": gen_cursed_laugh,
    "chmod_alarm": gen_chmod_alarm,
    "summon_gong": gen_summon_gong,
    "posix_click": gen_posix_click,
}


def generate_all(output_dir: str) -> None:
    os.makedirs(output_dir, exist_ok=True)
    for name, fn in GENERATORS.items():
        path = os.path.join(output_dir, f"{name}.wav")
        if not os.path.exists(path):
            write_wav(path, fn())
            print(f"[soundboard] synthesized {path}")


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sounds_dir = os.path.join(root, "sounds")
    for name, fn in GENERATORS.items():
        path = os.path.join(sounds_dir, f"{name}.wav")
        write_wav(path, fn())
        print(f"[soundboard] synthesized {path}")
