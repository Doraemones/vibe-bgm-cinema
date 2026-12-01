#!/usr/bin/env python3
"""Acoustic BPM, bar-level RMS/sub-bass structure & phase-locked splice finder.

Decodes BGM at 48kHz stereo using ffmpeg (`-err_detect ignore_err -vn`) and:
1. Reports per-bar total RMS and sub-bass (<150 Hz) RMS with structural tags
   (DROP / PRE-DROP VALLEY / BREAKDOWN / VACUUM / TAIL).
2. When `--target-duration` is set, searches integer 4-bar (or 2-bar) harmonic
   shifts near (orig_duration - target_duration) that bridge mid-song seamlessly
   into the studio outro tail at 1.000x original speed & pitch.
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    for candidate in sorted(winget_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe")):
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("ffmpeg executable not found on PATH or standard WinGet path")


def decode_stereo_f32(bgm_path: Path, sr: int = 48000) -> np.ndarray:
    ffmpeg = find_ffmpeg()
    raw = subprocess.check_output(
        [
            ffmpeg,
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
            str(sr),
            "-f",
            "f32le",
            "pipe:1",
        ]
    )
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def estimate_bpm(mono: np.ndarray, sr: int) -> float:
    hop = int(0.01 * sr)  # 10 ms frames = 100 Hz onset resolution
    n_frames = len(mono) // hop
    env = np.sqrt(np.mean(mono[: n_frames * hop].reshape(n_frames, hop) ** 2, axis=1))
    onset = np.maximum(0.0, np.diff(env, prepend=env[0]))
    onset -= onset.mean()
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1 :]
    lo_lag = int(round(60.0 / 160.0 * 100.0))
    hi_lag = int(round(60.0 / 80.0 * 100.0))
    best_lag = lo_lag + int(np.argmax(ac[lo_lag : hi_lag + 1]))
    raw_bpm = 60.0 / (best_lag * 0.01)
    # Snap cleanly when within 0.6 BPM of an integer or half-integer tempo
    if abs(raw_bpm - round(raw_bpm)) < 0.6:
        return float(round(raw_bpm))
    return round(raw_bpm, 2)


def lowpass_sub(mono: np.ndarray, sr: int, cutoff: float = 150.0) -> np.ndarray:
    b, a = butter(2, min(0.95, cutoff / (sr * 0.5)), btype="low")
    return lfilter(b, a, mono)


def rms_db(arr: np.ndarray) -> float:
    return 20.0 * math.log10(float(np.sqrt(np.mean(arr ** 2))) + 1e-9)


def analyze_bars(mono: np.ndarray, sr: int, bpm: float) -> list[tuple[int, float, float, float, float, str]]:
    bar_sec = 4.0 * (60.0 / bpm)
    sub = lowpass_sub(mono, sr, 150.0)
    n_bars = int(len(mono) / (bar_sec * sr))
    stats = []
    for b in range(n_bars):
        t0 = b * bar_sec
        t1 = t0 + bar_sec
        s0, s1 = int(round(t0 * sr)), int(round(t1 * sr))
        tot = rms_db(mono[s0:s1])
        sb = rms_db(sub[s0:s1])
        stats.append([b, t0, t1, tot, sb, ""])

    for i, row in enumerate(stats):
        tot, sb = row[3], row[4]
        prev_tot = stats[i - 1][3] if i > 0 else tot
        prev_sb = stats[i - 1][4] if i > 0 else sb
        if tot < -19.0 and i >= n_bars - 3:
            row[5] = "TAIL"
        elif sb < -21.0 and i > 0 and prev_tot > -9.5:
            row[5] = "PRE-DROP VALLEY / VACUUM"
        elif tot - prev_tot > 3.2 and sb - prev_sb > 5.0:
            row[5] = "DROP"
        elif tot < -9.8:
            row[5] = "QUIET / BREAKDOWN"
    return [tuple(r) for r in stats]


def find_best_splices(mono: np.ndarray, sr: int, bpm: float, target_dur: float, xf_dur: float = 3.0) -> list[dict]:
    orig_dur = len(mono) / sr
    beat_sec = 60.0 / bpm
    bar_sec = 4.0 * beat_sec
    ideal_shift = orig_dur - target_dur
    if ideal_shift <= bar_sec:
        return []

    # Candidate shifts quantized to integer 2-bar multiples (prefer 4-bar phrase lock)
    base_k = round(ideal_shift / (2.0 * bar_sec))
    cand_shifts = []
    for dk in range(-4, 5):
        sh = (base_k + dk) * (2.0 * bar_sec)
        if sh > bar_sec and orig_dur - sh >= 20.0:
            cand_shifts.append(sh)

    results = []
    n_xf = int(round(xf_dur * sr))
    for sh in cand_shifts:
        final_dur = orig_dur - sh
        if abs(final_dur - target_dur) > 12.0:
            continue
        # Search beat-aligned splice start in final outro lead-in window (4..24s before end)
        t_min = max(4.0 * bar_sec, final_dur - 22.0)
        t_max = max(t_min + beat_sec, final_dur - xf_dur - 3.5)
        best = None
        for b_idx in range(int(round(t_min / beat_sec)), int(round(t_max / beat_sec)) + 1):
            t0 = b_idx * beat_sec
            i_a0 = int(round(t0 * sr))
            i_a1 = i_a0 + n_xf
            i_b0_base = int(round((t0 + sh) * sr))
            if i_b0_base + n_xf + 160 >= len(mono) or i_b0_base < 160:
                continue
            seg_a = mono[i_a0:i_a1]
            # Coarse + fine phase offset scan (+-160 samples = +-3.3ms at 48kHz)
            for off in range(-160, 161, 4):
                seg_b = mono[i_b0_base + off : i_b0_base + off + n_xf]
                corr = float(np.corrcoef(seg_a, seg_b)[0, 1])
                rms_diff = abs(rms_db(seg_a) - rms_db(seg_b))
                is_four_bar = abs(round(sh / (4.0 * bar_sec)) - sh / (4.0 * bar_sec)) < 1e-3
                score = corr - 0.04 * rms_diff - 0.015 * abs(final_dur - target_dur) + (0.04 if is_four_bar else 0.0)
                if best is None or score > best["score"]:
                    best = {
                        "shift_sec": round(sh, 3),
                        "final_dur": round(final_dur, 3),
                        "xf_start": round(t0, 3),
                        "xf_dur": round(xf_dur, 3),
                        "sample_offset": off,
                        "corr": round(corr, 4),
                        "rms_a_db": round(rms_db(seg_a), 2),
                        "rms_b_db": round(rms_db(seg_b), 2),
                        "is_four_bar": is_four_bar,
                        "score": round(score, 4),
                    }
        if best:
            results.append(best)

    results.sort(key=lambda r: r["score"], reverse=True)
    return results


def main():
    p = argparse.ArgumentParser(description="Analyze BGM beat grid, energy drops, and 1.0x splice candidates.")
    p.add_argument("bgm_path", help="Path to BGM audio file (flac/wav/mp3/m4a)")
    p.add_argument("--bpm", type=float, default=120.0, help="Exact track BPM (use 0 to auto-estimate)")
    p.add_argument("--sr", type=int, default=48000, help="Decode sample rate (default 48000)")
    p.add_argument("--target-duration", type=float, default=None, help="Target video duration in seconds for 1.0x BGM splice scan")
    p.add_argument("--xf-dur", type=float, default=3.0, help="Raised-cosine splice crossfade length in seconds (default 3.0)")
    args = p.parse_args()

    bgm_path = Path(args.bgm_path)
    if not bgm_path.exists():
        raise SystemExit(f"BGM file not found: {bgm_path}")

    stereo = decode_stereo_f32(bgm_path, sr=args.sr)
    mono = stereo.mean(axis=1)
    orig_dur = len(mono) / args.sr
    bpm = estimate_bpm(mono, args.sr) if args.bpm <= 0 else args.bpm

    print(f"FILE: {bgm_path.name} | SR={args.sr} Hz | ORIG_DUR={orig_dur:.4f}s | BPM={bpm:.2f}")
    print(f"GLOBAL: rms={rms_db(mono):.2f} dB | peak={20*math.log10(float(np.abs(stereo).max())+1e-9):.2f} dB")
    print("\n--- BAR STRUCTURE ---")
    for b, t0, t1, tot, sb, tag in analyze_bars(mono, args.sr, bpm):
        tag_str = f"  <== {tag}" if tag else ""
        print(f"Bar {b:02d} ({t0:6.2f}-{t1:6.2f}s): tot={tot:6.2f} dB | sub={sb:6.2f} dB{tag_str}")

    if args.target_duration is not None:
        print(f"\n--- 1.000x PHASE-LOCKED SPLICE CANDIDATES (target={args.target_duration:.2f}s, xf={args.xf_dur:.1f}s) ---")
        cands = find_best_splices(mono, args.sr, bpm, args.target_duration, xf_dur=args.xf_dur)
        if not cands:
            print("No splice needed or target duration exceeds original track length.")
        for idx, c in enumerate(cands[:5], start=1):
            tag = "4-BAR" if c["is_four_bar"] else "2-BAR"
            print(
                f"#{idx} [{tag}] shift=-{c['shift_sec']:.3f}s -> final={c['final_dur']:.3f}s | "
                f"xf=[{c['xf_start']:.3f}..{c['xf_start']+c['xf_dur']:.3f}s] | "
                f"corr={c['corr']:.4f} off={c['sample_offset']} smp | "
                f"rms={c['rms_a_db']:.1f}/{c['rms_b_db']:.1f} dB"
            )


if __name__ == "__main__":
    main()
