"""Generate the seeded teacher-style lesson videos for rec-001/rec-002.

Produces a slide-based MP4 with synthesized narration (macOS `say`) and a
matching WEBVTT transcript whose cue timings align with the audio. Output
files land at:

    backend/uploads/recordings/<uuid>/video.mp4
    backend/uploads/recordings/<uuid>/transcript.vtt

This is a build-time tool, not a runtime dependency: the resulting `.mp4`
files are committed and shipped inside the Docker image (see Dockerfile
`COPY . .`), so playback never reaches out to the network.

Requires: ffmpeg + macOS `say` on PATH, plus Pillow for slide rendering.
Run via `uv run --with pillow python scripts/generate_lesson_videos.py`
so Pillow is available without polluting the project's pyproject.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
UPLOADS = ROOT / "uploads" / "recordings"

# A common landscape resolution that plays back cleanly in the Zoom-style
# 16:9 player without needing scale filters at runtime.
WIDTH, HEIGHT = 1280, 720


@dataclass
class Slide:
    """One narrated step in a lesson. `body_lines` are stacked on the slide
    under the title; `narration` is the spoken script that becomes both the
    audio track and the matching transcript cue."""

    title: str
    body_lines: list[str]
    narration: str


@dataclass
class Lesson:
    uuid: str
    topic_label: str  # Shown as the slide header on every frame.
    speaker: str  # Used as the transcript speaker prefix.
    slides: list[Slide]


LESSONS: list[Lesson] = [
    Lesson(
        uuid="rec-001",
        topic_label="Lesson: Intro to React & JSX",
        speaker="Instructor",
        slides=[
            Slide(
                title="What is React?",
                body_lines=[
                    "A JavaScript library for building user interfaces.",
                    "Components describe what the UI should look like.",
                ],
                narration=(
                    "React is a JavaScript library for building user "
                    "interfaces. You write components that describe what "
                    "the UI should look like for a given state."
                ),
            ),
            Slide(
                title="JSX in one line",
                body_lines=[
                    "JSX lets you write HTML-like syntax in JavaScript.",
                    "const el = <h1>Hello, world!</h1>",
                ],
                narration=(
                    "JSX lets you write HTML-like syntax directly inside "
                    "JavaScript. It compiles down to React.createElement calls."
                ),
            ),
            Slide(
                title="Props and state",
                body_lines=[
                    "Props are inputs passed from the parent.",
                    "State is data the component owns and updates.",
                ],
                narration=(
                    "Components take props as inputs from their parent, and "
                    "they manage their own state for things that change over time."
                ),
            ),
            Slide(
                title="Re-rendering",
                body_lines=[
                    "When state changes, React re-renders the component.",
                    "The virtual DOM diffs and updates only what changed.",
                ],
                narration=(
                    "When state or props change, React re-renders the "
                    "component, then diffs the virtual DOM and updates only "
                    "the parts of the page that actually changed."
                ),
            ),
        ],
    ),
    Lesson(
        uuid="rec-002",
        topic_label="Lesson: Async/Await & Fetch API",
        speaker="Instructor",
        slides=[
            Slide(
                title="Why async?",
                body_lines=[
                    "Network calls take time and shouldn't block the UI.",
                    "Async lets the browser stay responsive while waiting.",
                ],
                narration=(
                    "Network calls take time. Async code lets the browser "
                    "stay responsive while it waits for the server to respond."
                ),
            ),
            Slide(
                title="The fetch API",
                body_lines=[
                    "fetch(url) returns a promise.",
                    "The promise resolves to a Response object.",
                ],
                narration=(
                    "Fetch takes a URL and returns a promise. That promise "
                    "resolves to a Response object you can read from."
                ),
            ),
            Slide(
                title="async / await syntax",
                body_lines=[
                    "const res = await fetch('/api/users');",
                    "const data = await res.json();",
                ],
                narration=(
                    "Inside an async function, await lets you write "
                    "asynchronous code that reads top-to-bottom. First await "
                    "the response, then await the parsed JSON."
                ),
            ),
            Slide(
                title="Handling errors",
                body_lines=[
                    "Wrap awaits in try / catch.",
                    "Check res.ok before reading the body.",
                ],
                narration=(
                    "Wrap your awaits in a try-catch block to handle network "
                    "failures, and always check the ok flag on the response "
                    "before reading the body."
                ),
            ),
        ],
    ),
]


def _check_tools() -> None:
    for tool in ("ffmpeg", "ffprobe", "say"):
        if shutil.which(tool) is None:
            sys.exit(f"error: `{tool}` not found on PATH")


def _run(cmd: list[str]) -> None:
    """Run a subprocess, surfacing stderr on failure so ffmpeg errors are
    actually readable in the terminal."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(f"command failed: {' '.join(cmd[:3])}…")


def _synthesize_audio(narration: str, out_aac: Path) -> float:
    """Render one narration line through `say` and transcode to AAC. Returns
    the resulting duration in seconds (used to drive slide timings)."""
    with tempfile.TemporaryDirectory() as td:
        aiff = Path(td) / "out.aiff"
        # `-r 175` is a slightly slower-than-default rate so the narration
        # feels lecture-paced rather than rushed.
        _run(["say", "-v", "Samantha", "-r", "175", "-o", str(aiff), narration])
        # Re-encode to AAC at 128k mono so the final mux doesn't have to
        # reconcile sample-rate/channel mismatches.
        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(aiff),
                "-ac",
                "1",
                "-ar",
                "44100",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                str(out_aac),
            ]
        )
    return _probe_duration(out_aac)


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    """Pick a system font that supports basic ASCII + the punctuation our
    scripts use. Helvetica.ttc on macOS is a TTC (collection) — Pillow
    handles those fine."""
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _render_slide_png(lesson: Lesson, slide: Slide, out_png: Path) -> None:
    """Render a single slide PNG (1280x720). The layout cascades vertically:
    topic header, then slide title, then body bullets, with an accent bar
    along the bottom."""
    img = Image.new("RGB", (WIDTH, HEIGHT), (16, 18, 32))
    draw = ImageDraw.Draw(img)

    draw.text((60, 60), lesson.topic_label, fill=(154, 160, 170), font=_load_font(30))
    draw.text((60, 140), slide.title, fill=(255, 255, 255), font=_load_font(56))

    body_font = _load_font(38)
    for idx, line in enumerate(slide.body_lines):
        y = 280 + idx * 70
        draw.text((80, y), line, fill=(230, 232, 238), font=body_font)

    # Accent bar across the bottom matches the player's blue.
    draw.rectangle((60, 620, 60 + 1160, 620 + 4), fill=(45, 140, 255))
    img.save(out_png, format="PNG")


def _render_slide(
    lesson: Lesson, slide: Slide, duration: float, out_mp4: Path
) -> None:
    """Render one slide as a still video of `duration` seconds by looping a
    pre-rendered PNG through ffmpeg. Splitting the text rendering into
    Pillow keeps us off ffmpeg's optional drawtext filter (which the brew
    binary isn't built with)."""
    with tempfile.TemporaryDirectory() as td:
        png_path = Path(td) / "slide.png"
        _render_slide_png(lesson, slide, png_path)
        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-loop",
                "1",
                "-i",
                str(png_path),
                "-t",
                f"{duration:.3f}",
                "-r",
                "30",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                str(out_mp4),
            ]
        )


def _format_vtt_time(seconds: float) -> str:
    total_ms = int(round(seconds * 1000))
    h, rem_ms = divmod(total_ms, 3600 * 1000)
    m, rem_ms = divmod(rem_ms, 60 * 1000)
    s, ms = divmod(rem_ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _build_lesson(lesson: Lesson) -> None:
    out_dir = UPLOADS / lesson.uuid
    out_dir.mkdir(parents=True, exist_ok=True)
    final_video = out_dir / "video.mp4"
    final_vtt = out_dir / "transcript.vtt"

    print(f"[{lesson.uuid}] generating {len(lesson.slides)} slides…")

    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)
        slide_videos: list[Path] = []
        slide_audios: list[Path] = []
        cue_starts: list[float] = []
        cue_ends: list[float] = []

        running_offset = 0.0
        for idx, slide in enumerate(lesson.slides):
            audio_path = td / f"audio_{idx}.m4a"
            audio_dur = _synthesize_audio(slide.narration, audio_path)
            # Pad each slide slightly so narration doesn't start the instant
            # the slide appears — gives the viewer half a second to read.
            slide_dur = audio_dur + 0.6
            video_path = td / f"slide_{idx}.mp4"
            _render_slide(lesson, slide, slide_dur, video_path)

            slide_audios.append(audio_path)
            slide_videos.append(video_path)
            cue_starts.append(running_offset + 0.3)
            cue_ends.append(running_offset + 0.3 + audio_dur)
            running_offset += slide_dur

        # ffmpeg concat demuxer needs a list-of-files manifest. The slide
        # videos are already encoded with the same parameters (size, codec,
        # pix_fmt), so concat-without-reencode works.
        concat_video_list = td / "videos.txt"
        concat_video_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in slide_videos)
        )
        concat_audio_list = td / "audios.txt"
        concat_audio_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in slide_audios)
        )

        merged_video = td / "video.mp4"
        merged_audio = td / "audio.m4a"
        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_video_list),
                "-c",
                "copy",
                str(merged_video),
            ]
        )

        # Audio: each clip gets prefixed by 0.3s of silence (the read-time
        # pad) and trailed by ~0.3s so it lines up with the slide window.
        # Easiest is to render per-slide padded audio, then concat.
        padded_audios: list[Path] = []
        for idx, audio_path in enumerate(slide_audios):
            padded = td / f"padded_{idx}.m4a"
            _run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(audio_path),
                    "-af",
                    "adelay=300|300,apad=pad_dur=0.3",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    str(padded),
                ]
            )
            padded_audios.append(padded)
        concat_padded_list = td / "padded.txt"
        concat_padded_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in padded_audios)
        )
        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_padded_list),
                "-c",
                "copy",
                str(merged_audio),
            ]
        )

        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(merged_video),
                "-i",
                str(merged_audio),
                "-c:v",
                "copy",
                "-c:a",
                "copy",
                "-shortest",
                "-movflags",
                "+faststart",
                str(final_video),
            ]
        )

        # Transcript: one cue per slide, time-aligned with the narration.
        vtt_lines = ["WEBVTT", ""]
        for slide, start, end in zip(lesson.slides, cue_starts, cue_ends):
            vtt_lines.append(
                f"{_format_vtt_time(start)} --> {_format_vtt_time(end)}"
            )
            vtt_lines.append(f"{lesson.speaker}: {slide.narration}")
            vtt_lines.append("")
        final_vtt.write_text("\n".join(vtt_lines), encoding="utf-8")

        size = final_video.stat().st_size
        print(
            f"[{lesson.uuid}] wrote {final_video.relative_to(ROOT)} "
            f"({size:,} bytes, {running_offset:.1f}s)"
        )
        print(f"[{lesson.uuid}] wrote {final_vtt.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--only",
        choices=[lesson.uuid for lesson in LESSONS],
        help="Only regenerate one lesson",
    )
    args = parser.parse_args()

    _check_tools()
    targets = [
        lesson for lesson in LESSONS if args.only is None or lesson.uuid == args.only
    ]
    for lesson in targets:
        _build_lesson(lesson)


if __name__ == "__main__":
    main()
