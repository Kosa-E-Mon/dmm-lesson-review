from __future__ import annotations

import csv
import shutil
import subprocess
from pathlib import Path

from build_review_video import draw_section_slide, draw_slide


ROOT = Path(".").resolve()
SOURCE_VIDEO = ROOT / "generated_review_video.mp4"
BACKUP_VIDEO = ROOT / "generated_review_video_edge_voice_before_section_slides.mp4"
OUT_VIDEO = ROOT / "generated_review_video.mp4"
WORK = ROOT / "_section_rebuild"
WORK.mkdir(exist_ok=True)
def resolve_ffmpeg() -> str:
    candidates = sorted((ROOT / "tts_runtime_fresh2" / "imageio_ffmpeg" / "binaries").glob("ffmpeg-*"))
    if candidates:
        return str(candidates[0])
    installed = shutil.which("ffmpeg")
    if installed:
        return installed
    raise FileNotFoundError("ffmpeg が見つかりません。PATHに追加するか tts_runtime_fresh2 を配置してください。")


FFMPEG = resolve_ffmpeg()


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def read_old_timeline() -> list[dict[str, str]]:
    with open("review_video_timeline.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def make_video_from_rows(rows: list[dict[str, str]], out: Path) -> None:
    for p in WORK.glob("base_slide_*.png"):
        p.unlink()
    frames = WORK / "base_frames.txt"
    with frames.open("w", encoding="utf-8") as f:
        for row in rows:
            idx = int(row["index"])
            img = WORK / f"base_slide_{idx:04d}.png"
            part = row["part"]
            counter = row["counter"].replace("Hiro", "Tutor")
            speaker = ""
            if part == "Natural English Dialogue":
                if "Tutor" in counter:
                    speaker = "Tutor"
                elif "Masato" in counter:
                    speaker = "Masato"
            draw_slide(
                img,
                part,
                counter,
                row["screen_main"],
                row["screen_sub"],
                "Short pause" if row["audio_text"] == "[silent pause]" and part == "Natural English Dialogue" else row.get("footer", ""),
                speaker,
            )
            f.write(f"file '{img.as_posix()}'\n")
            f.write(f"duration {float(row['duration_seconds']):.3f}\n")
        f.write(f"file '{(WORK / f'base_slide_{int(rows[-1]['index']):04d}.png').as_posix()}'\n")
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(frames), "-fps_mode", "vfr", "-pix_fmt", "yuv420p", str(WORK / "base_slides.mp4")])
    run([FFMPEG, "-y", "-i", str(WORK / "base_slides.mp4"), "-i", str(BACKUP_VIDEO), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-c:a", "copy", "-shortest", str(out)])


def make_section_clip(name: str, label: str, title: str, japanese: str, footer: str, accent: tuple[int, int, int], duration: float) -> Path:
    img = WORK / f"{name}.png"
    clip = WORK / f"{name}.mp4"
    draw_section_slide(img, label, title, japanese, footer, accent)
    run([
        FFMPEG,
        "-y",
        "-loop",
        "1",
        "-i",
        str(img),
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=48000:cl=mono",
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-shortest",
        str(clip),
    ])
    return clip


def cut_clip(src: Path, name: str, start: float, end: float) -> Path:
    out = WORK / f"{name}.mp4"
    run([FFMPEG, "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}", "-c:v", "libx264", "-c:a", "aac", "-b:a", "96k", str(out)])
    return out


def concat_clips(clips: list[Path], out: Path) -> None:
    txt = WORK / "concat.txt"
    txt.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(txt), "-c", "copy", str(out)])


def write_new_timeline(rows: list[dict[str, str]], inserts: list[tuple[str, float]]) -> None:
    # Keep the detailed per-item CSV mostly intact, but shift rows after inserted section breaks.
    starts = {
        "opening": 0.0,
        "section1": 8.918,
        "section2": 236.222,
        "section3": 315.410,
        "section4": 386.066,
    }
    insert_points = [
        (0.0, 4.0, "Opening slide"),
        (8.918, 4.0, "Section slide 1"),
        (236.222, 4.0, "Section slide 2"),
        (315.410, 4.0, "Section slide 3"),
        (386.066, 4.0, "Section slide 4"),
    ]
    new_rows = []
    idx = 1
    current_shift = 0.0
    for point, dur, label in insert_points:
        new_rows.append({
            "index": idx,
            "start_seconds": round(point + current_shift, 3),
            "end_seconds": round(point + current_shift + dur, 3),
            "duration_seconds": dur,
            "part": "Section Break" if point else "DMM Lesson Review",
            "counter": label,
            "screen_main": label,
            "screen_sub": "",
            "audio_text": "[silent section slide]",
        })
        idx += 1
        current_shift += dur
        for row in rows:
            start = float(row["start_seconds"])
            if abs(start - point) < 0.001:
                break
    # Simpler timeline: include original rows shifted by all prior inserted pauses.
    for row in rows:
        start = float(row["start_seconds"])
        end = float(row["end_seconds"])
        shift = sum(d for p, d, _ in insert_points if p <= start)
        row = dict(row)
        row["index"] = idx
        row["start_seconds"] = round(start + shift, 3)
        row["end_seconds"] = round(end + shift, 3)
        row["counter"] = row["counter"].replace("Hiro", "Tutor")
        new_rows.append(row)
        idx += 1
    with open("review_video_timeline.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(new_rows[0].keys()))
        writer.writeheader()
        writer.writerows(new_rows)


def main() -> None:
    if not BACKUP_VIDEO.exists():
        shutil.copy2(SOURCE_VIDEO, BACKUP_VIDEO)
    rows = read_old_timeline()
    base_fixed = WORK / "base_fixed.mp4"
    make_video_from_rows(rows, base_fixed)

    opening = make_section_clip("opening", "Review", "DMM Lesson Review", "自然災害と雪国観光の英語レビュー", "Vocabulary -> Dialogue -> Speech -> Translation", (0, 112, 86), 4.0)
    sec1 = make_section_clip("section1", "Vocabulary", "1. Useful Phrases and Vocabulary", "単語リスト", "Listen and repeat.", (0, 112, 86), 4.0)
    sec2 = make_section_clip("section2", "Dialogue", "2. Natural English Dialogue", "ネイティブ風会話", "Listen to the natural version.", (40, 102, 135), 4.0)
    sec3 = make_section_clip("section3", "Speech", "3. Speech English Only", "英語のみスピーチ", "Listen first. Then practice reading aloud.", (125, 91, 47), 4.0)
    sec4 = make_section_clip("section4", "Translation", "4. Translation Practice", "反訳練習：日本語 -> 無音 -> 英語", "Say the English during the silent pause.", (102, 76, 145), 4.0)

    clips = [
        opening,
        cut_clip(base_fixed, "intro", 0.0, 8.918),
        sec1,
        cut_clip(base_fixed, "vocab", 8.918, 236.222),
        sec2,
        cut_clip(base_fixed, "dialogue", 236.222, 315.410),
        sec3,
        cut_clip(base_fixed, "speech", 315.410, 386.066),
        sec4,
        cut_clip(base_fixed, "translation", 386.066, float(rows[-1]["end_seconds"])),
    ]
    tmp_out = WORK / "generated_review_video_with_sections.mp4"
    concat_clips(clips, tmp_out)
    shutil.copy2(tmp_out, OUT_VIDEO)
    write_new_timeline(rows, [])


if __name__ == "__main__":
    main()
