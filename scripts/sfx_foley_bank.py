#!/usr/bin/env python3
"""Reusable Physical Verb SFX Bank, 1.0x Phase-Locked Splice, & Dual-Band Sidechain Mixer.

Fixes the commercial-BGM-masking issue (`BGM too hot vs thin SFX`) via:
1. Default `-9.5 dB` BGM bed (`0.335x`) for brickwall-mastered `-5 dBFS` commercial tracks.
2. `+1.5 dB` Physical Verb Foley bus with warm analog soft saturation (`tanh`) for audible transient body.
3. Dual-band sidechain envelope ducking: `-6.5 dB` broadband duck + extra `-3.0 dB` midrange (500-4500 Hz) carve.
4. Climax vacuum pull (`0.10x` / `-20 dB`) ahead of singularity explosions + mandatory `FOLEY_AUDIBILITY_QA`.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, lfilter

SR = 48000


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    for candidate in sorted(winget_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe")):
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("ffmpeg executable not found on PATH or WinGet path")


def format_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h, rem = divmod(ms_total, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def hz(semi: float, root_semi: float = 6.0) -> float:
    """Convert scale semitones to Hz relative to root_semi above C4 (D4=2, F#4=6, A4=9)."""
    return 261.6256 * (2.0 ** ((semi + root_semi) / 12.0))


def lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    b, a = butter(2, min(0.95, cutoff / (SR * 0.5)), btype="low")
    return lfilter(b, a, x, axis=0)


def highpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    b, a = butter(2, min(0.95, cutoff / (SR * 0.5)), btype="high")
    return lfilter(b, a, x, axis=0)


def bandpass(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return highpass(lowpass(x, hi), lo)


def env_exp(n: int, tau: float, attack: float = 0.004) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / SR
    att = np.clip(t / max(1e-4, attack), 0.0, 1.0)
    return att * np.exp(-t / max(1e-3, tau))


def pan_stereo(mono: np.ndarray, p: float = 0.0) -> np.ndarray:
    ang = (np.clip(p, -1.0, 1.0) + 1.0) * math.pi * 0.25
    return np.stack([mono * math.cos(ang), mono * math.sin(ang)], axis=1).astype(np.float32)


def tone(freq: float, dur: float, tau: float, partials=((1.0, 1.0),), attack: float = 0.004) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    for mult, amp in partials:
        sig += amp * np.sin(2.0 * math.pi * freq * mult * t)
    return sig * env_exp(n, tau, attack)


# --- 22 Procedural Physical Verb Instruments ---
def ev_tick(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    f = float(p.get("freq", hz(12 + int(p.get("pitch", 0)) * 2, root)))
    n = int(0.18 * SR)
    click = tone(f, 0.18, 0.030, ((1.0, 1.0), (2.9, 0.35)), attack=0.001)
    air = highpass(rng.standard_normal(n).astype(np.float32), 3400) * env_exp(n, 0.006, 0.001) * 0.24
    return pan_stereo((click + air) * 0.38 * p.get("gain", 1.0), rng.uniform(-0.25, 0.25))


def ev_tock(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    f = float(p.get("freq", hz(5 + int(p.get("pitch", 0)) * 2, root)))
    n = int(0.24 * SR)
    body = tone(f, 0.24, 0.044, ((1.0, 1.0), (2.4, 0.35), (4.6, 0.12)), attack=0.0015)
    return pan_stereo(body * 0.34 * p.get("gain", 1.0), rng.uniform(-0.35, 0.35))


def ev_soft(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    f = float(p.get("freq", hz(int(p.get("pitch", 0)), root)))
    sig = tone(f, 1.4, 0.42, ((1.0, 1.0), (2.0, 0.34), (3.0, 0.12)), attack=0.025)
    return pan_stereo(sig * 0.28 * p.get("gain", 1.0), float(p.get("pan", rng.uniform(-0.2, 0.2))))


def ev_bloom(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    notes = p.get("notes", [0, 7, 12])
    dur = float(p.get("dur", 3.2))
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    out = np.zeros((n, 2), dtype=np.float32)
    swell = np.sin(np.clip(t / 0.85, 0.0, 1.0) * math.pi * 0.5) * np.exp(-t / 1.45)
    for k, nt in enumerate(notes):
        mono = (
            np.sin(2.0 * math.pi * hz(nt - 12, root) * t)
            + 0.34 * np.sin(4.0 * math.pi * hz(nt - 12 + 0.04, root) * t)
        ) * swell
        out += pan_stereo(mono * 0.15, (k - len(notes) * 0.5) * 0.22)
    return out * p.get("gain", 1.0)


def ev_shimmer(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(2.6 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    freqs = p.get("freqs", [hz(0, root), hz(3, root), hz(7, root), hz(12, root), hz(15, root)])
    out = np.zeros(n, dtype=np.float32)
    for k, f in enumerate(freqs):
        out += np.sin(2.0 * math.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-(((t - 0.22 - k * 0.07) / 0.50) ** 2))
    return pan_stereo(out * 0.10 * p.get("gain", 1.0), 0.0)


def ev_thud(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.80 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f0 = float(p.get("freq", hz(-24, root)))
    f = f0 + 95.0 * np.exp(-t / 0.04)
    sub = np.sin(2.0 * np.pi * np.cumsum(f) / SR) * env_exp(n, 0.22, 0.002)
    tex = lowpass(rng.standard_normal(n).astype(np.float32), 760) * env_exp(n, 0.06, 0.002) * 0.45
    return pan_stereo((sub * 0.65 + tex) * p.get("gain", 1.0), 0.0)


def ev_shear(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(1.15 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    noise = bandpass(rng.standard_normal(n).astype(np.float32), 700, 5200)
    sweep = np.sin(2.0 * math.pi * (460.0 - 310.0 * t) * t) * 0.45
    sig = (noise * 0.60 + sweep) * env_exp(n, 0.25, 0.003)
    return np.stack([sig, np.roll(sig, 220)], axis=1) * 0.64 * p.get("gain", 1.0)


def ev_freeze(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(2.2 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    freqs = p.get("freqs", [1760.0, 2637.0, 3520.0])
    ring = (
        np.sin(2.0 * math.pi * freqs[0] * t) * 0.50
        + np.sin(2.0 * math.pi * freqs[1] * t) * 0.36
        + np.sin(2.0 * math.pi * freqs[2] * t) * 0.22
    ) * env_exp(n, 0.54, 0.002)
    ecg_n = int(0.55 * SR)
    ecg_t = np.arange(ecg_n, dtype=np.float32) / SR
    ecg = np.zeros(n, dtype=np.float32)
    ecg[:ecg_n] = np.sin(2.0 * math.pi * 1318.51 * ecg_t) * np.exp(-ecg_t / 0.16) * 0.28
    breath = highpass(rng.standard_normal(n).astype(np.float32), 3600) * env_exp(n, 0.15, 0.003) * 0.30
    return np.stack([ring + breath + ecg, np.roll(ring, 140) - breath * 0.45 + ecg * 0.95], axis=1) * 0.52 * p.get("gain", 1.0)


def ev_crack(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.45 * SR)
    sig = np.zeros(n, dtype=np.float32)
    for k in range(5):
        pos = int((k * 0.022 + rng.uniform(0, 0.012)) * SR)
        m = min(900, n - pos)
        seg = highpass(rng.standard_normal(m).astype(np.float32), 1800) * np.exp(-np.arange(m) / 115.0)
        sig[pos : pos + m] += seg * (0.98 - 0.12 * k)
    return pan_stereo(sig * 0.62 * p.get("gain", 1.0), rng.uniform(-0.32, 0.32))


def ev_rise(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    dur = float(p.get("dur", 8.5))
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / dur
    sub = np.sin(2.0 * math.pi * np.cumsum(74.0 + 136.0 * (u ** 2.3)) / SR) * (u ** 1.9) * 0.26
    air = bandpass(rng.standard_normal(n).astype(np.float32), 450, 5600) * (u ** 2.6) * 0.20
    return np.stack([sub + air, sub + np.roll(air, 300)], axis=1) * p.get("gain", 1.0)


def ev_sword_rain_whoosh(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(1.65 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / 1.65
    wind = bandpass(rng.standard_normal(n).astype(np.float32), 420, 5000) * (np.sin(u * math.pi) ** 1.05)
    whistle = np.sin(2.0 * math.pi * np.cumsum(920.0 - 480.0 * u) / SR) * (u ** 0.7) * np.exp(-t / 1.1) * 0.20
    return np.stack([wind * 0.32 + whistle, np.roll(wind, 280) * 0.32 + np.roll(whistle, 180)], axis=1) * p.get("gain", 1.0)


def ev_sword_arrest_lock(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    thud = ev_thud(rng, {"freq": 46.25, "gain": 0.95}, root)
    tick = ev_tick(rng, {"freq": 1318.51, "gain": 1.05}, root)
    n = max(len(thud), len(tick))
    out = np.zeros((n, 2), dtype=np.float32)
    out[: len(thud)] += thud * 0.88
    out[: len(tick)] += tick * 0.95
    return out * p.get("gain", 1.0)


def ev_crimson_shockwave(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(1.25 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 92.5 + 92.5 * np.exp(-t / 0.18)
    sweep = np.sin(2.0 * math.pi * np.cumsum(f) / SR) * env_exp(n, 0.36, 0.004)
    grit = bandpass(rng.standard_normal(n).astype(np.float32), 320, 1800) * env_exp(n, 0.18, 0.003) * 0.32
    th = ev_thud(rng, {"freq": 55.0, "gain": 1.10}, root)
    out = pan_stereo(sweep * 0.45 + grit, 0.0)
    out[: len(th)] += th * 0.78
    return out * p.get("gain", 1.0)


def ev_sword_glide(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(1.25 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / 1.25
    sheen = highpass(rng.standard_normal(n).astype(np.float32), 2500) * (np.sin(u * math.pi) ** 1.3) * 0.20
    hum = np.sin(2.0 * math.pi * (440.0 + 114.37 * u) * t) * np.sin(u * math.pi) * 0.15
    sig = sheen + hum
    ang = (np.linspace(-0.45, 0.45, n, dtype=np.float32) + 1.0) * math.pi * 0.25
    return np.stack([sig * np.cos(ang), sig * np.sin(ang)], axis=1) * p.get("gain", 1.0)


def ev_barrier_recoil(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.65 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    zap = np.sin(2.0 * math.pi * (1480.0 - 920.0 * t) * t) * env_exp(n, 0.085, 0.001) * 0.38
    snap = highpass(rng.standard_normal(n).astype(np.float32), 2800) * env_exp(n, 0.025, 0.001) * 0.40
    tk = ev_tock(rng, {"freq": 369.99, "gain": 1.10}, root)
    th = ev_thud(rng, {"freq": 55.0, "gain": 0.95}, root)
    out = np.zeros((max(n, len(th)), 2), dtype=np.float32)
    out[:n] += np.stack([zap + snap, np.roll(zap - snap * 0.6, 80)], axis=1)
    out[: len(tk)] += tk * 0.88
    out[: len(th)] += th * 0.68
    return out * p.get("gain", 1.0)


def ev_blade_draw_slice(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.32 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / 0.32
    freq = 1200.0 + 3800.0 * (u ** 1.5)
    ring = np.sin(2.0 * math.pi * np.cumsum(freq) / SR) * (u ** 1.3) * 0.26
    air = highpass(rng.standard_normal(n).astype(np.float32), 3600) * (u ** 1.8) * 0.30
    return np.stack([ring + air, np.roll(ring, 55) + air * 0.85], axis=1) * p.get("gain", 1.0)


def ev_drop_slice_impact(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(2.2 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    sub = np.sin(2.0 * math.pi * 73.999 * t) * env_exp(n, 0.65, 0.004) * 0.50
    halo = (np.sin(2.0 * math.pi * 440.0 * t) + 0.45 * np.sin(2.0 * math.pi * 659.25 * t)) * env_exp(n, 0.72, 0.01) * 0.20
    crack = ev_crack(rng, {"gain": 0.95}, root)
    out = pan_stereo(sub + halo, 0.0)
    out[: len(crack)] += crack * 0.75
    return out * p.get("gain", 1.0)


def ev_throat_bend(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.85 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / 0.85
    f = 369.99 * (1.0 - 0.38 * np.sin(u * math.pi)) + 880.0 * (u ** 2.2) * 0.25
    sig = np.sin(2.0 * math.pi * np.cumsum(f) / SR) * (np.sin(u * math.pi) ** 0.8) * 0.28
    return np.stack([sig, np.roll(sig, 110)], axis=1) * p.get("gain", 1.0)


def ev_heartbeat_lubdub(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(0.42 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    lub = np.sin(2.0 * math.pi * 68.0 * t) * env_exp(n, 0.048, 0.004) * 0.54
    dub_off = int(0.14 * SR)
    dub = np.zeros(n, dtype=np.float32)
    m = n - dub_off
    td = np.arange(m, dtype=np.float32) / SR
    dub[dub_off:] = np.sin(2.0 * math.pi * 52.0 * td) * env_exp(m, 0.055, 0.004) * 0.44
    return pan_stereo((lub + dub) * p.get("gain", 1.0), 0.0)


def ev_lattice_compress_zip(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(1.85 * SR)
    out = np.zeros((n, 2), dtype=np.float32)
    for k, dt in enumerate((0.0, 0.34, 0.62, 0.86, 1.06, 1.24)):
        tk = ev_tick(rng, {"freq": 554.37 * (1.12 ** k), "gain": 0.72 + 0.06 * k}, root)
        i0 = int(dt * SR)
        out[i0 : min(n, i0 + len(tk))] += tk[: min(len(tk), n - i0)]
    ping = ev_tick(rng, {"freq": 880.0, "gain": 1.25}, root)
    halo = tone(880.0, 0.35, 0.14, ((1.0, 0.28), (2.0, 0.09)), attack=0.002)
    p0 = int(1.52 * SR)
    out[p0 : min(n, p0 + len(ping))] += ping[: min(len(ping), n - p0)]
    out[p0 : min(n, p0 + len(halo))] += pan_stereo(halo[: min(len(halo), n - p0)], 0.0)
    return out * p.get("gain", 1.0)


def ev_singularity_implode(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    dur = float(p.get("dur", 0.92))
    n = int(dur * SR)
    u = (np.arange(n, dtype=np.float32) / SR) / dur
    wh = bandpass(rng.standard_normal(n).astype(np.float32), 280, 6200) * (u ** 3.2) * 0.48
    pinch = np.sin(2.0 * math.pi * np.cumsum(220.0 + 760.0 * (u ** 2.8)) / SR) * (u ** 2.4) * 0.36
    out = np.stack([wh + pinch, np.roll(wh, 120) + pinch * 0.96], axis=1)
    gate = int(0.018 * SR)
    out[-gate:] *= np.linspace(1.0, 0.0, gate, dtype=np.float32)[:, None]
    return out * p.get("gain", 1.0)


def ev_singularity_explosion(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    n = int(2.35 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    out = np.zeros((n, 2), dtype=np.float32)

    f_sub = 34.0 + 131.0 * np.exp(-t / 0.055)
    sub_cannon = np.sin(2.0 * math.pi * np.cumsum(f_sub) / SR) * env_exp(n, 0.38, 0.0015) * 0.68
    out += pan_stereo(sub_cannon, 0.0)

    for k, off in enumerate((0.0, 0.032)):
        cr = ev_crack(rng, {"gain": 1.30 - 0.15 * k}, root)
        i0 = int(off * SR)
        out[i0 : min(n, i0 + len(cr))] += cr[: min(len(cr), n - i0)] * 0.90

    for _ in range(28):
        pos = int((0.015 + rng.uniform(0.0, 1.35) ** 1.35) * SR)
        if pos >= n - 64:
            continue
        m = min(int(0.14 * SR), n - pos)
        sf = float(rng.uniform(1950.0, 9600.0))
        ts = np.arange(m, dtype=np.float32) / SR
        ping = (np.sin(2.0 * math.pi * sf * ts) * 0.55 + bandpass(rng.standard_normal(m).astype(np.float32), 2000, 9500) * 0.45) * env_exp(m, 0.028, 0.001)
        amp = 0.25 * (1.0 - pos / (1.8 * SR))
        out[pos : pos + m] += pan_stereo(ping * max(0.06, amp), float(rng.uniform(-0.88, 0.88)))

    n_blast = int(1.0 * SR)
    blast_hi = bandpass(rng.standard_normal(n_blast).astype(np.float32), 550, 4400) * env_exp(n_blast, 0.15, 0.002)
    blast_lo = bandpass(rng.standard_normal(n_blast).astype(np.float32), 180, 900) * env_exp(n_blast, 0.34, 0.004)
    out[:n_blast] += np.stack([blast_hi * 0.48 + blast_lo * 0.54, np.roll(blast_hi, 170) * 0.48 + blast_lo * 0.54], axis=1)

    core = (0.58 * np.sin(2.0 * math.pi * 46.25 * t) + 0.38 * np.sin(2.0 * math.pi * 92.50 * t)) * env_exp(n, 0.85, 0.02) * 0.42
    out += pan_stereo(core, 0.0)
    return out * p.get("gain", 1.0)


def ev_bamboo_clatter(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Resonant bamboo slip drop & wooden scroll clatter."""
    count = int(p.get("count", 4))
    dur = 0.25 + count * 0.09
    n = int(dur * SR)
    out = np.zeros((n, 2), dtype=np.float32)
    for k in range(count):
        pos = int((k * 0.055 + rng.uniform(0.0, 0.02)) * SR)
        m = min(int(0.18 * SR), n - pos)
        if m <= 32:
            continue
        f0 = float(p.get("freq", 680.0)) * rng.uniform(0.92, 1.15)
        w1 = tone(f0, m / SR, 0.022, ((1.0, 1.0), (2.09, 0.55), (4.18, 0.24)), attack=0.001)[:m]
        snap = bandpass(rng.standard_normal(m).astype(np.float32), 1400, 4600) * env_exp(m, 0.009, 0.001) * 0.42
        hit = (w1 * 0.48 + snap) * (0.95 - 0.12 * k)
        out[pos : pos + m] += pan_stereo(hit, float(rng.uniform(-0.45, 0.45)))
    return out * p.get("gain", 1.0)


def ev_brush_ink_stroke(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Calligraphy wolf-hair brush sweeping ink across textured Xuan paper."""
    dur = float(p.get("dur", 0.55))
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / dur
    env = (np.sin(u * math.pi) ** 0.75) * env_exp(n, dur * 0.65, 0.015)
    sweep = bandpass(rng.standard_normal(n).astype(np.float32), 1200.0, 4800.0) * env * 0.42
    fiber = bandpass(rng.standard_normal(n).astype(np.float32), 320.0, 1100.0) * env * 0.28
    harmonic = np.sin(2.0 * math.pi * (hz(12, root) * 0.5 + 140.0 * u) * t) * env * 0.08
    pan = np.linspace(-0.35, 0.35, n, dtype=np.float32)
    ang = (pan + 1.0) * math.pi * 0.25
    mono = (sweep + fiber + harmonic) * p.get("gain", 1.0)
    return np.stack([mono * np.cos(ang), mono * np.sin(ang)], axis=1).astype(np.float32)


def _delay_shift(x: np.ndarray, shift: int) -> np.ndarray:
    """Zero-padded causal stereo delay to prevent np.roll tail wrap-around steps."""
    if shift <= 0 or shift >= len(x):
        return x.copy()
    out = np.zeros_like(x)
    out[shift:] = x[:-shift]
    return out


def ev_bronze_halberd_clash(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Archaic bronze halberd draw, metallic blade ring, and heavy court impact."""
    n = int(1.35 * SR)
    f0 = float(p.get("freq", 510.0))
    ring = tone(
        f0,
        1.35,
        0.34,
        ((1.0, 0.85), (2.33, 0.58), (5.25, 0.30), (7.90, 0.14)),
        attack=0.0015,
    )
    slash = bandpass(rng.standard_normal(n).astype(np.float32), 1800, 6800) * env_exp(n, 0.055, 0.002) * 0.48
    th = ev_thud(rng, {"freq": 58.0, "gain": 0.95}, root)
    out = np.stack([ring * 0.38 + slash, _delay_shift(ring, 95) * 0.38 + slash * 0.9], axis=1)
    out[: len(th)] += th * 0.72
    return out * p.get("gain", 1.0)


def ev_brazier_fire_crackle(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Roaring bronze brazier flames consuming bamboo slips with ember pops."""
    dur = float(p.get("dur", 1.85))
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    u = t / dur
    env = np.sin(np.clip(u / 0.18, 0.0, 1.0) * math.pi * 0.5) * np.exp(-np.maximum(0.0, t - dur * 0.55) / 0.65)
    rumble = bandpass(rng.standard_normal(n).astype(np.float32), 90.0, 420.0) * env * 0.48
    hiss = bandpass(rng.standard_normal(n).astype(np.float32), 1600.0, 5800.0) * env * 0.18
    out = np.stack([rumble + hiss, _delay_shift(rumble, 190) + _delay_shift(hiss, 130)], axis=1).astype(np.float32)
    for _ in range(int(p.get("pops", 18))):
        pos = int(rng.uniform(0.04, dur - 0.12) * SR)
        m = min(int(0.045 * SR), n - pos)
        if m <= 32:
            continue
        raw_pop = bandpass(rng.standard_normal(m).astype(np.float32), 2200.0, 9500.0)
        raw_pop /= float(np.abs(raw_pop).max()) + 1e-6
        pop = raw_pop * env_exp(m, 0.005, 0.001) * float(rng.uniform(0.24, 0.45))
        out[pos : pos + m] += pan_stereo(pop, float(rng.uniform(-0.75, 0.75)))
    return out * p.get("gain", 1.0)


def ev_jade_seal_crumble(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Imperial jade seal stamp followed by crystal fractures & sifting golden dust."""
    n = int(2.20 * SR)
    out = np.zeros((n, 2), dtype=np.float32)
    stamp = ev_thud(rng, {"freq": 52.0, "gain": 1.15}, root)
    out[: len(stamp)] += stamp
    for k, dt in enumerate((0.28, 0.52, 0.74, 0.92)):
        cr = ev_crack(rng, {"gain": 0.95 + 0.12 * k}, root)
        i0 = int(dt * SR)
        out[i0 : min(n, i0 + len(cr))] += cr[: min(len(cr), n - i0)] * 0.85
    s0 = int(0.85 * SR)
    m = n - s0
    ts = np.arange(m, dtype=np.float32) / SR
    dust = bandpass(rng.standard_normal(m).astype(np.float32), 3400.0, 12500.0) * (np.sin(np.clip(ts / 0.25, 0.0, 1.0) * math.pi * 0.5) * np.exp(-ts / 0.58)) * 0.34
    out[s0:] += np.stack([dust, _delay_shift(dust, 110)], axis=1)
    return out * p.get("gain", 1.0)


def ev_bronze_bell_toll(rng: np.random.Generator, p: dict, root: float = 6.0) -> np.ndarray:
    """Solemn imperial Bianzhong bronze bell toll with rich stereo shimmer."""
    dur = float(p.get("dur", 3.60))
    n = int(dur * SR)
    f0 = float(p.get("freq", hz(0, root) * 0.5))
    ring = tone(
        f0,
        dur,
        1.15,
        ((1.0, 0.92), (1.498, 0.50), (2.01, 0.38), (2.99, 0.24), (4.16, 0.12)),
        attack=0.003,
    )
    mallet = lowpass(rng.standard_normal(n).astype(np.float32), 620.0) * env_exp(n, 0.025, 0.002) * 0.36
    stereo = np.stack([ring * 0.44 + mallet, _delay_shift(ring, 160) * 0.44 + mallet], axis=1).astype(np.float32)
    return stereo * p.get("gain", 1.0)


EV_MAP = {
    "tick": ev_tick,
    "tock": ev_tock,
    "soft": ev_soft,
    "bloom": ev_bloom,
    "shimmer": ev_shimmer,
    "thud": ev_thud,
    "shear": ev_shear,
    "freeze": ev_freeze,
    "crack": ev_crack,
    "rise": ev_rise,
    "sword_rain_whoosh": ev_sword_rain_whoosh,
    "sword_arrest_lock": ev_sword_arrest_lock,
    "crimson_shockwave": ev_crimson_shockwave,
    "sword_glide": ev_sword_glide,
    "barrier_recoil": ev_barrier_recoil,
    "blade_draw_slice": ev_blade_draw_slice,
    "drop_slice_impact": ev_drop_slice_impact,
    "throat_bend": ev_throat_bend,
    "heartbeat_lubdub": ev_heartbeat_lubdub,
    "lattice_compress_zip": ev_lattice_compress_zip,
    "singularity_implode": ev_singularity_implode,
    "singularity_explosion": ev_singularity_explosion,
    "bamboo_clatter": ev_bamboo_clatter,
    "brush_ink_stroke": ev_brush_ink_stroke,
    "bronze_halberd_clash": ev_bronze_halberd_clash,
    "brazier_fire_crackle": ev_brazier_fire_crackle,
    "jade_seal_crumble": ev_jade_seal_crumble,
    "bronze_bell_toll": ev_bronze_bell_toll,
}


def decode_bgm(bgm_path: Path) -> np.ndarray:
    raw = subprocess.check_output(
        [
            find_ffmpeg(),
            "-err_detect",
            "ignore_err",
            "-v",
            "error",
            "-i",
            str(bgm_path),
            "-vn",
            "-ac",
            "2",
            "-ar",
            str(SR),
            "-f",
            "f32le",
            "pipe:1",
        ]
    )
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def splice_bgm_phase_locked(
    raw: np.ndarray,
    target_dur: float,
    xf_start: float | None = None,
    xf_dur: float = 3.0,
    shift_sec: float = 0.0,
    sample_offset: int = 0,
) -> np.ndarray:
    """Keep 1.000x original speed & pitch while bridging mid-song seamlessly into studio outro tail."""
    arr = raw.copy()
    ramp = min(len(arr), int(0.20 * SR))
    arr[:ramp] *= np.linspace(0.0, 1.0, ramp, dtype=np.float32)[:, None]
    pk = float(np.abs(arr).max()) or 1.0
    if pk > 0.98:
        arr = arr / pk * 0.94

    n_samples = int(round(target_dur * SR))
    if xf_start is None or shift_sec <= 0.0:
        out = arr[:n_samples] if len(arr) >= n_samples else np.pad(arr, ((0, n_samples - len(arr)), (0, 0)))
        return out

    s_a0 = int(round(xf_start * SR))
    n_xf = int(round(xf_dur * SR))
    s_a1 = s_a0 + n_xf
    s_b0 = int(round((xf_start + shift_sec) * SR)) + int(sample_offset)
    s_b1 = s_b0 + n_xf

    out = np.zeros((n_samples, 2), dtype=np.float32)
    out[:s_a0] = arr[:s_a0]
    u = np.linspace(0.0, 1.0, n_xf, dtype=np.float32)[:, None]
    w = 0.5 - 0.5 * np.cos(math.pi * u)
    out[s_a0:s_a1] = arr[s_a0:s_a1] * (1.0 - w) + arr[s_b0:s_b1] * w
    rem = n_samples - s_a1
    avail = min(rem, max(0, len(arr) - s_b1))
    if avail > 0:
        out[s_a1 : s_a1 + avail] = arr[s_b1 : s_b1 + avail]

    assert not np.isnan(out).any() and not np.isinf(out).any(), "NaN/Inf in spliced BGM"
    rms_pre = 20.0 * math.log10(float(np.sqrt(np.mean(out[max(0, s_a0 - SR) : s_a0] ** 2))) + 1e-9)
    rms_mid = 20.0 * math.log10(float(np.sqrt(np.mean(out[s_a0:s_a1] ** 2))) + 1e-9)
    rms_post = 20.0 * math.log10(float(np.sqrt(np.mean(out[s_a1 : min(n_samples, s_a1 + SR)] ** 2))) + 1e-9)
    jump = max(float(np.abs(out[s_a0] - out[s_a0 - 1]).max()), float(np.abs(out[s_a1] - out[s_a1 - 1]).max()))
    print(f"SPLICE_QA pre={rms_pre:.2f}dB mid={rms_mid:.2f}dB post={rms_post:.2f}dB max_step_jump={jump:.4f}")
    return out


def fft_reverb(x: np.ndarray, rng: np.random.Generator, t60: float = 1.65, wet: float = 0.22) -> np.ndarray:
    n_ir = int(t60 * SR)
    t = np.arange(n_ir, dtype=np.float32) / SR
    ir = bandpass(rng.standard_normal((n_ir, 2)).astype(np.float32) * np.exp(-6.9 * t / t60)[:, None], lo=240.0, hi=5600.0)
    fade_in = int(0.012 * SR)
    ir[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)[:, None]
    ir /= np.sqrt((ir ** 2).sum(axis=0)).max() + 1e-12
    wetsig = np.stack([fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in (0, 1)], axis=1)
    return x + wetsig * wet


def render_foley_track(n_samples: int, events: list[tuple], root_semi: float = 6.0, seed: int = 20261201) -> np.ndarray:
    rng = np.random.default_rng(seed)
    dry = np.zeros((n_samples, 2), dtype=np.float32)
    for when, kind, params in events:
        if kind not in EV_MAP:
            raise KeyError(f"Unknown Foley verb '{kind}'")
        sig = EV_MAP[kind](rng, params, root_semi)
        i0 = max(0, int(round(when * SR)))
        i1 = min(n_samples, i0 + len(sig))
        if i1 > i0:
            dry[i0:i1] += sig[: i1 - i0]
    return dry


def _follower_norm(foley_dry: np.ndarray, n_samples: int, attack_ms: float = 6.0, release_ms: float = 260.0) -> np.ndarray:
    mono_abs = np.max(np.abs(foley_dry), axis=1).astype(np.float32)
    hop = 24
    n_hops = int(math.ceil(n_samples / hop))
    peak_blk = np.pad(mono_abs, (0, n_hops * hop - n_samples)).reshape(n_hops, hop).max(axis=1)
    att_h = math.exp(-hop / (attack_ms * 0.001 * SR))
    rel_h = math.exp(-hop / (release_ms * 0.001 * SR))
    env_h = np.empty(n_hops, dtype=np.float32)
    cur = 0.0
    for i, x in enumerate(peak_blk):
        coef = att_h if x > cur else rel_h
        cur = coef * cur + (1.0 - coef) * float(x)
        env_h[i] = cur
    env = np.interp(np.arange(n_samples, dtype=np.float32), np.arange(n_hops, dtype=np.float32) * hop, env_h)
    return np.clip((env - 0.025) / 0.22, 0.0, 1.0).astype(np.float32)


def mix_bgm_and_foley(
    bgm: np.ndarray,
    foley_dry: np.ndarray,
    bgm_db: float = -9.5,
    foley_db: float = 1.5,
    duck_db: float = -6.5,
    mid_carve_db: float = -3.0,
    vacuum_windows: list[tuple[float, float, float, float]] | None = None,
    seed: int = 20261201,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mix commercial BGM cleanly below Physical Verb SFX with dual-band sidechain & saturation.

    Returns (mixed_master, bgm_ducked, foley_scaled) so caller can run `audit_foley_audibility`.
    """
    n_samples = len(bgm)
    rng = np.random.default_rng(seed)

    # 1. Warm analog transient saturation on dry Foley + high-passed hall reverb + transient knee cap
    # (Prevents a single climax explosion transient from forcing a whole-track gain reduction.)
    drive = 1.35
    foley_warm = np.tanh(foley_dry * drive) / math.tanh(drive)
    foley_wet = lowpass(fft_reverb(foley_warm, rng, t60=1.65, wet=0.22), 16500.0)
    foley_scaled = soft_knee_limit(foley_wet * (10.0 ** (foley_db / 20.0)), knee=0.48, ceiling=0.68)

    # 2. BGM headroom scaling (-9.5 dB default sits ~ -20 LUFS under commercial -5 dBFS tracks)
    bgm_scaled = bgm * (10.0 ** (bgm_db / 20.0))

    # 3. Dual-band sidechain ducking: broadband (-6.5 dB) + midrange carve (500-4500 Hz, -3.0 dB)
    norm_env = _follower_norm(foley_dry, n_samples, attack_ms=6.0, release_ms=260.0)
    min_broad = 10.0 ** (duck_db / 20.0)
    duck_broad = 1.0 - (1.0 - min_broad) * norm_env

    # Vacuum pull windows: (t_implode, t_boom, vac_min_lin=0.10, rec_sec=0.42)
    t = np.arange(n_samples, dtype=np.float32) / SR
    vac = np.ones(n_samples, dtype=np.float32)
    for t_imp, t_boom, v_min, rec_s in (vacuum_windows or []):
        t_hold = t_imp + 0.45 * (t_boom - t_imp)
        t_edge = max(t_hold + 0.01, t_boom - 0.02)
        m1 = (t >= t_imp) & (t < t_hold)
        vac[m1] = 1.0 - (1.0 - v_min) * ((t[m1] - t_imp) / max(1e-4, t_hold - t_imp))
        m2 = (t >= t_hold) & (t < t_edge)
        vac[m2] = v_min
        m3 = (t >= t_edge) & (t < t_boom)
        vac[m3] = v_min + (0.38 - v_min) * ((t[m3] - t_edge) / max(1e-4, t_boom - t_edge))
        m4 = (t >= t_boom) & (t < t_boom + rec_s)
        vac[m4] = 0.38 + 0.62 * ((t[m4] - t_boom) / max(1e-4, rec_s))

    bgm_mid = bandpass(bgm_scaled, 500.0, 4500.0)
    mid_depth = 1.0 - (10.0 ** (mid_carve_db / 20.0))
    bgm_carved = bgm_scaled - bgm_mid * (mid_depth * norm_env[:, None])
    bgm_ducked = bgm_carved * np.minimum(duck_broad, vac)[:, None]

    mixed = bgm_ducked + foley_scaled
    tail_fade = min(n_samples, int(0.25 * SR))
    mixed[-tail_fade:] *= np.linspace(1.0, 0.0, tail_fade, dtype=np.float32)[:, None]

    pk = float(np.abs(mixed).max()) or 1.0
    if pk > 0.96:
        scale = 0.95 / pk
        mixed *= scale
        bgm_ducked *= scale
        foley_scaled *= scale
    return mixed.astype(np.float32), bgm_ducked.astype(np.float32), foley_scaled.astype(np.float32)


def audit_foley_audibility(
    foley_scaled: np.ndarray,
    bgm_ducked: np.ndarray,
    events: list[tuple],
    min_median_margin_db: float = 3.5,
) -> bool:
    """Verify Physical Verb SFX perceptually cuts above ducked BGM across [when, when+0.25s] windows."""
    n = len(foley_scaled)
    margins = []
    warnings = []
    for when, kind, _ in events:
        i0 = max(0, int(round(when * SR)))
        i1 = min(n, int(round((when + 0.25) * SR)))
        if i1 - i0 < 64:
            continue
        f_seg = foley_scaled[i0:i1]
        b_seg = bgm_ducked[i0:i1]
        b_rms = 20.0 * math.log10(float(np.sqrt(np.mean(b_seg ** 2))) + 1e-9)
        f_rms = 20.0 * math.log10(float(np.sqrt(np.mean(f_seg ** 2))) + 1e-9)
        f_pk = 20.0 * math.log10(float(np.abs(f_seg).max()) + 1e-9)
        # Transient perceived loudness blends peak punch and 250ms RMS body
        eff_margin = (0.45 * f_pk + 0.55 * f_rms) - b_rms
        margins.append(eff_margin)
        if eff_margin < 2.0:
            warnings.append((when, kind, eff_margin, f_pk - b_rms, f_rms - b_rms))

    med = float(np.median(margins)) if margins else 0.0
    print(f"FOLEY_AUDIBILITY_QA events={len(margins)} median_margin={med:+.2f}dB min_req=+{min_median_margin_db:.1f}dB")
    for w_t, w_k, eff, pkm, rm in warnings:
        print(f"  [WARN low SFX headroom] t={w_t:.2f}s {w_k}: eff={eff:+.2f}dB (pk_vs_bgm={pkm:+.2f}dB rms_vs_bgm={rm:+.2f}dB)")
    ok = med >= min_median_margin_db
    print("FOLEY_AUDIBILITY_QA PASS" if ok else "FOLEY_AUDIBILITY_QA FAIL")
    return ok


def soft_knee_limit(x: np.ndarray, knee: float = 0.62, ceiling: float = 0.84) -> np.ndarray:
    """Keep signals below `knee` linear and smoothly saturate transients toward `ceiling`."""
    x64 = x.astype(np.float64)
    ax = np.abs(x64)
    mask = ax > knee
    if not np.any(mask):
        return x.astype(np.float32)
    span = max(1e-6, ceiling - knee)
    out = x64.copy()
    out[mask] = np.sign(x64[mask]) * (knee + span * np.tanh((ax[mask] - knee) / span))
    return out.astype(np.float32)


def write_pcm16_wav(arr: np.ndarray, dst_wav: Path, limit_peak: float = 0.95) -> None:
    """Write 48 kHz stereo PCM16 WAV with transparent ffmpeg limiter guard if peak exceeds ceiling."""
    dst_wav = Path(dst_wav)
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    pk = float(np.max(np.abs(arr))) if len(arr) else 0.0
    if pk <= limit_peak:
        pcm = (np.clip(arr, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(str(dst_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(pcm.tobytes())
        return
    tmp_f32 = dst_wav.with_name(f"_tmp_{dst_wav.stem}_f32.wav")
    wavfile.write(str(tmp_f32), SR, arr.astype(np.float32))
    try:
        subprocess.run(
            [
                find_ffmpeg(),
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(tmp_f32),
                "-af",
                f"alimiter=limit={limit_peak}:attack=2:release=40:level=disabled",
                "-c:a",
                "pcm_s16le",
                "-ar",
                str(SR),
                str(dst_wav),
            ],
            check=True,
        )
    finally:
        tmp_f32.unlink(missing_ok=True)


def export_m4a(
    mixed: np.ndarray,
    out_m4a: Path,
    target_i: float = -15.5,
    target_tp: float = -2.8,
) -> None:
    """Encode mix via soft-knee pre-cap + 2-pass linear EBU R128 loudnorm into 256k AAC (TP <= -1.1 dBFS)."""
    import re
    out_m4a = Path(out_m4a)
    out_m4a.parent.mkdir(parents=True, exist_ok=True)
    guarded = soft_knee_limit(mixed, knee=0.48, ceiling=0.68)
    raw_wav = out_m4a.with_name(f"_tmp_{out_m4a.stem}_f32.wav")
    wavfile.write(str(raw_wav), SR, guarded.astype(np.float32))
    ff = find_ffmpeg()
    try:
        p1 = subprocess.run(
            [ff, "-y", "-i", str(raw_wav), "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA=11:print_format=json", "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=True,
        )
        tail = p1.stderr[p1.stderr.rfind("Parsed_loudnorm") :]
        m_json = re.search(r"\{[\s\S]*?\}", tail)
        if m_json:
            d = json.loads(m_json.group(0))
            flt = (
                f"loudnorm=I={target_i}:TP={target_tp}:LRA=11"
                f":measured_I={d['input_i']}:measured_LRA={d['input_lra']}"
                f":measured_tp={d['input_tp']}:measured_thresh={d['input_thresh']}"
                f":offset={d['target_offset']}:linear=true"
            )
        else:
            flt = f"loudnorm=I={target_i}:TP={target_tp}:LRA=11"
        subprocess.run(
            [
                ff,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(raw_wav),
                "-af",
                flt,
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                "-ar",
                str(SR),
                str(out_m4a),
            ],
            check=True,
        )
    finally:
        raw_wav.unlink(missing_ok=True)


def export_stems_and_master(
    mixed: np.ndarray,
    bgm_ducked: np.ndarray,
    foley_scaled: np.ndarray,
    out_m4a: Path,
    stems_dir: Path,
) -> tuple[Path, Path]:
    """Export lossless 48 kHz PCM16 BGM & Foley stems plus peak-safe AAC master."""
    stems_dir = Path(stems_dir)
    stems_dir.mkdir(parents=True, exist_ok=True)
    stem_bgm = stems_dir / "stem_bgm_ducked.wav"
    stem_sfx = stems_dir / "stem_sfx_foley.wav"
    write_pcm16_wav(bgm_ducked, stem_bgm, limit_peak=0.95)
    write_pcm16_wav(soft_knee_limit(foley_scaled, knee=0.68, ceiling=0.90), stem_sfx, limit_peak=0.95)
    export_m4a(mixed, Path(out_m4a))
    return stem_bgm, stem_sfx


def export_timeline_and_srt(out_dir: Path, title: str, bgm_name: str, bpm: float, duration: float, subtitles: list[dict], prefix: str = ""):
    fps = 30
    total_frames = int(round(duration * fps))
    tl_name = f"timeline{prefix}.json"
    srt_name = f"subtitles{prefix}.srt"
    timeline = {
        "title": title,
        "bgm": bgm_name,
        "bgm_speed": 1.0,
        "visual_speed": 1.5,
        "bpm": bpm,
        "beat_phase": 0.25,
        "fps": fps,
        "duration": duration,
        "total_frames": total_frames,
        "subtitles": subtitles,
    }
    (out_dir / tl_name).write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    srt_lines = []
    for idx, sub in enumerate(subtitles, start=1):
        txt = sub["line1"] + ("\n" + sub["line2"] if sub.get("line2") else "")
        srt_lines.append(f"{idx}\n{format_srt_ts(sub['start'])} --> {format_srt_ts(sub['end'])}\n{txt}\n")
    (out_dir / srt_name).write_text("\n".join(srt_lines), encoding="utf-8")


def run_self_test() -> None:
    """Synthetic brickwall -5 dBFS BGM + Physical Verb SFX + Singularity Implosion/Explosion test."""
    dur = 12.0
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(42)

    # Commercial -5 dBFS brickwall synth+drums bed
    kick = np.sin(2.0 * np.pi * (55.0 + 90.0 * np.exp(-((t % 0.5) / 0.04))) * (t % 0.5)) * np.exp(-(t % 0.5) / 0.14)
    synth = (
        np.sin(2.0 * np.pi * 220.0 * t)
        + 0.7 * np.sin(2.0 * np.pi * 554.37 * t)
        + 0.5 * np.sin(2.0 * np.pi * 880.0 * t)
    ) * 0.45 + bandpass(rng.standard_normal(n).astype(np.float32), 600, 7500) * 0.30
    bgm = np.stack([kick + synth, np.roll(kick + synth, 11)], axis=1).astype(np.float32)
    bgm = np.tanh(bgm * 1.8) * (10.0 ** (-5.0 / 20.0) / 0.85)  # ~ -5 dBFS RMS brickwall
    spliced = splice_bgm_phase_locked(bgm, dur, xf_start=4.0, xf_dur=1.0, shift_sec=2.0, sample_offset=0)

    events = [
        (0.50, "sword_arrest_lock", {"gain": 1.05}),
        (1.25, "bamboo_clatter", {"count": 4, "gain": 1.15}),
        (2.00, "bronze_halberd_clash", {"gain": 1.20}),
        (3.10, "brush_ink_stroke", {"gain": 1.15}),
        (4.00, "freeze", {"freqs": [1760.0, 2637.0, 3520.0], "gain": 1.45}),
        (5.00, "jade_seal_crumble", {"gain": 1.20}),
        (6.40, "brazier_fire_crackle", {"dur": 1.35, "gain": 1.25}),
        (8.05, "singularity_implode", {"dur": 0.93, "gain": 1.30}),
        (9.00, "singularity_explosion", {"gain": 1.65}),
        (9.10, "bronze_bell_toll", {"dur": 2.40, "gain": 1.10}),
    ]
    foley_dry = render_foley_track(n, events, root_semi=6.0)
    mixed, bgm_d, foley_s = mix_bgm_and_foley(spliced, foley_dry, vacuum_windows=[(8.05, 9.00, 0.10, 0.42)])
    pk = float(np.abs(mixed).max())
    assert pk <= 0.99, f"Clipping before loudnorm: {pk}"
    ok = audit_foley_audibility(foley_s, bgm_d, events, min_median_margin_db=3.5)
    assert ok, "Self-test Foley audibility margin fell below +3.5 dB"
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        m4a = td_path / "selftest.m4a"
        stem_bgm, stem_sfx = export_stems_and_master(mixed, bgm_d, foley_s, m4a, td_path / "stems")
        assert m4a.exists() and m4a.stat().st_size > 10000
        assert stem_bgm.exists() and stem_sfx.exists()
        eb = subprocess.run(
            [find_ffmpeg(), "-nostats", "-i", str(m4a), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True,
            text=True,
            check=True,
        )
        import re
        tp_m = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", eb.stderr)
        tp_db = float(tp_m[-1]) if tp_m else -99.0
        assert tp_db <= -1.0, f"AAC True Peak too high: {tp_db:.2f} dBFS"
        print(f"SELF_TEST_OK peak={pk:.4f} aac_tp={tp_db:.2f}dBFS (no clipping)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Physical Verb SFX Bank & Dual-Band Sidechain Mixer")
    p.add_argument("--self-test", action="store_true", help="Verify SFX audibility against -5 dBFS BGM")
    args = p.parse_args()
    if args.self_test:
        run_self_test()
    else:
        print("Import helpers from sfx_foley_bank or run with --self-test")
