#!/usr/bin/env python3
"""Parameterized Jianying / CapCut multi-track draft builder & validator (pyJianYingDraft).

Builds editable multi-track drafts (separate BGM ducked stem, Physical Foley stem,
discrete scene video clips, and optional text/SRT tracks) from a JSON timeline plan
without hardcoded machine-specific paths or paid VIP effects.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional


def _import_jy():
    try:
        import pyJianYingDraft as draft
        return draft
    except ImportError as exc:
        raise ImportError(
            "pyJianYingDraft is required to build Jianying drafts: pip install pyJianYingDraft"
        ) from exc


def parse_microseconds(draft: Any, val: Any) -> int:
    """Convert numeric seconds or duration string (e.g. '1.5s') to microseconds."""
    if isinstance(val, (int, float)):
        return int(round(float(val) * 1_000_000))
    if isinstance(val, str):
        return draft.tim(val)
    raise ValueError(f"Unsupported time value: {val!r}")


def parse_timerange(draft: Any, item: dict[str, Any], prefix: str = "") -> Any:
    """Build a pyJianYingDraft Timerange from start + duration/end keys."""
    start_key = f"{prefix}start" if prefix else "start"
    dur_key = f"{prefix}duration" if prefix else "duration"
    end_key = f"{prefix}end" if prefix else "end"

    start_val = item.get(start_key, 0)
    dur_val = item.get(dur_key)
    end_val = item.get(end_key)

    if isinstance(start_val, (int, float)) and (
        isinstance(dur_val, (int, float)) or isinstance(end_val, (int, float))
    ):
        if dur_val is not None:
            return draft.trange_seconds(float(start_val), duration=float(dur_val))
        return draft.trange_seconds(float(start_val), end=float(end_val))

    start_us = parse_microseconds(draft, start_val)
    if dur_val is not None:
        return draft.Timerange(start_us, parse_microseconds(draft, dur_val))
    if end_val is not None:
        return draft.Timerange(start_us, parse_microseconds(draft, end_val) - start_us)
    raise ValueError(f"Missing duration/end in clip item: {item!r}")


def parse_clip_settings(draft: Any, cfg: Optional[dict[str, Any]]) -> Any:
    if not cfg:
        return None
    return draft.ClipSettings(
        alpha=float(cfg.get("alpha", 1.0)),
        flip_horizontal=bool(cfg.get("flip_horizontal", False)),
        flip_vertical=bool(cfg.get("flip_vertical", False)),
        rotation=float(cfg.get("rotation", 0.0)),
        scale_x=float(cfg.get("scale_x", 1.0)),
        scale_y=float(cfg.get("scale_y", 1.0)),
        transform_x=float(cfg.get("transform_x", 0.0)),
        transform_y=float(cfg.get("transform_y", 0.0)),
    )


def parse_text_style(draft: Any, cfg: Optional[dict[str, Any]]) -> Any:
    cfg = cfg or {}
    color_raw = cfg.get("color", [1.0, 1.0, 1.0])
    return draft.TextStyle(
        size=float(cfg.get("size", 8.0)),
        bold=bool(cfg.get("bold", False)),
        italic=bool(cfg.get("italic", False)),
        underline=bool(cfg.get("underline", False)),
        color=(float(color_raw[0]), float(color_raw[1]), float(color_raw[2])),
        alpha=float(cfg.get("alpha", 1.0)),
        align=int(cfg.get("align", 0)),
        vertical=bool(cfg.get("vertical", False)),
        letter_spacing=int(cfg.get("letter_spacing", 0)),
        line_spacing=int(cfg.get("line_spacing", 0)),
        auto_wrapping=bool(cfg.get("auto_wrapping", False)),
        max_line_width=float(cfg.get("max_line_width", 0.82)),
    )


def build_draft_from_plan(
    plan: dict[str, Any],
    draft_root: str,
    override_name: Optional[str] = None,
) -> Path:
    """Create a multi-track Jianying draft folder from a JSON plan dictionary."""
    draft = _import_jy()
    track_map = {
        "video": draft.TrackType.video,
        "audio": draft.TrackType.audio,
        "text": draft.TrackType.text,
    }

    draft_name = override_name or plan["name"]
    width = int(plan.get("width", 1920))
    height = int(plan.get("height", 1080))
    fps = int(plan.get("fps", 30))
    allow_replace = bool(plan.get("allow_replace", True))
    maintrack_adsorb = bool(plan.get("maintrack_adsorb", True))

    Path(draft_root).mkdir(parents=True, exist_ok=True)
    folder = draft.DraftFolder(draft_root)
    script = folder.create_draft(
        draft_name,
        width,
        height,
        fps=fps,
        maintrack_adsorb=maintrack_adsorb,
        allow_replace=allow_replace,
    )

    tracks = plan.get("tracks", [])
    if tracks:
        specs = [
            draft.TrackSpec(track_map[t["type"]], t["name"], mute=bool(t.get("mute", False)))
            for t in tracks
        ]
        script.append_tracks(specs)

    for track in tracks:
        t_type = track["type"]
        t_name = track["name"]
        if t_type == "video":
            for clip in track.get("clips", []):
                src = clip.get("path") or clip.get("src")
                seg = draft.VideoSegment(
                    src,
                    parse_timerange(draft, clip),
                    source_timerange=(
                        parse_timerange(draft, clip, prefix="source_")
                        if ("source_duration" in clip or "source_end" in clip)
                        else None
                    ),
                    speed=float(clip["speed"]) if "speed" in clip else None,
                    volume=float(clip.get("volume", 1.0)),
                    change_pitch=bool(clip.get("change_pitch", False)),
                    clip_settings=parse_clip_settings(draft, clip.get("clip_settings")),
                )
                if "fade_in" in clip or "fade_out" in clip:
                    seg.add_fade(
                        parse_microseconds(draft, clip.get("fade_in", 0)),
                        parse_microseconds(draft, clip.get("fade_out", 0)),
                    )
                script.add_segment(seg, t_name)
        elif t_type == "audio":
            for clip in track.get("clips", []):
                src = clip.get("path") or clip.get("src")
                seg = draft.AudioSegment(
                    src,
                    parse_timerange(draft, clip),
                    source_timerange=(
                        parse_timerange(draft, clip, prefix="source_")
                        if ("source_duration" in clip or "source_end" in clip)
                        else None
                    ),
                    speed=float(clip["speed"]) if "speed" in clip else None,
                    volume=float(clip.get("volume", 1.0)),
                    change_pitch=bool(clip.get("change_pitch", False)),
                )
                if "fade_in" in clip or "fade_out" in clip:
                    seg.add_fade(
                        parse_microseconds(draft, clip.get("fade_in", 0)),
                        parse_microseconds(draft, clip.get("fade_out", 0)),
                    )
                script.add_segment(seg, t_name)
        elif t_type == "text":
            if track.get("srt"):
                script.import_srt(
                    track["srt"],
                    t_name,
                    time_offset=float(track.get("srt_offset", 0.0)),
                    text_style=parse_text_style(draft, track.get("srt_style")),
                    clip_settings=parse_clip_settings(draft, track.get("srt_clip_settings"))
                    or draft.ClipSettings(transform_y=-0.8),
                )
            for clip in track.get("clips", []):
                seg = draft.TextSegment(
                    clip["text"],
                    parse_timerange(draft, clip),
                    style=parse_text_style(draft, clip.get("style")),
                    clip_settings=parse_clip_settings(draft, clip.get("clip_settings")),
                )
                script.add_segment(seg, t_name)

    script.save()
    return Path(draft_root) / draft_name


def validate_draft_json(draft_dir: Path, expected_types: Optional[list[str]] = None) -> dict[str, Any]:
    """Validate draft_content.json tracks, non-zero duration, and referenced local media paths."""
    content_file = draft_dir / "draft_content.json"
    meta_file = draft_dir / "draft_meta_info.json"
    if not content_file.exists():
        raise FileNotFoundError(f"Missing draft_content.json in {draft_dir}")
    if not meta_file.exists():
        raise FileNotFoundError(f"Missing draft_meta_info.json in {draft_dir}")

    data = json.loads(content_file.read_text(encoding="utf-8"))
    tracks = data.get("tracks", [])
    track_types = [t.get("type") for t in tracks]
    duration_us = int(data.get("duration", 0))
    if duration_us <= 0:
        raise ValueError(f"Invalid draft duration ({duration_us} us) in {content_file}")

    for t in expected_types or []:
        if t not in track_types:
            raise ValueError(f"Expected track type {t!r} missing; found {track_types}")

    materials = data.get("materials", {})
    checked_paths: list[str] = []
    for key in ("videos", "audios"):
        for mat in materials.get(key, []):
            p = mat.get("path")
            if p:
                if not Path(p).exists():
                    raise FileNotFoundError(f"Referenced media missing: {p}")
                checked_paths.append(p)

    return {
        "draft_dir": str(draft_dir),
        "duration_s": round(duration_us / 1_000_000.0, 3),
        "track_types": track_types,
        "media_count": len(checked_paths),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build & validate a multi-track Jianying 5.9 draft from JSON plan")
    parser.add_argument("--plan", required=True, help="Path to draft plan JSON")
    parser.add_argument(
        "--draft-root",
        default=os.environ.get("JIANYING_DRAFT_ROOT", ""),
        help="Target Jianying Drafts directory (or set JIANYING_DRAFT_ROOT env var)",
    )
    parser.add_argument("--name", default=None, help="Optional draft folder name override")
    args = parser.parse_args()

    if not args.draft_root:
        raise ValueError("Pass --draft-root <path-to-drafts-folder> or set JIANYING_DRAFT_ROOT")

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    draft_dir = build_draft_from_plan(plan, draft_root=args.draft_root, override_name=args.name)
    expected = list(dict.fromkeys(t["type"] for t in plan.get("tracks", [])))
    summary = validate_draft_json(draft_dir, expected_types=expected)
    print("DRAFT_OK:", json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
