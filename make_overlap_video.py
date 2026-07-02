#!/usr/bin/env python3
"""Create an English/Japanese overlapping-practice video from audio and word timestamps.

The script auto-detects files from ./input by default, or accepts explicit paths:

    python make_overlap_video.py
    python make_overlap_video.py --audio path/to/audio.wav --timestamps path/to/timestamps.json --script path/to/script.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import textwrap
import zipfile
from dataclasses import dataclass, asdict
from html import unescape
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET


VIDEO_W = 1280
VIDEO_H = 720
FPS = 30

AUDIO_EXTS = {".wav", ".mp3", ".m4a"}
SCRIPT_EXTS = {".csv", ".xlsx", ".json", ".docx"}

OUTPUT_DIR = Path("output")
DEFAULT_INPUT_DIR = Path("input")

VIDEO_OUT = OUTPUT_DIR / "output_overlap_lesson.mp4"
ASS_OUT = OUTPUT_DIR / "output_subtitles.ass"
ENG_SRT_OUT = OUTPUT_DIR / "english.srt"
JPN_SRT_OUT = OUTPUT_DIR / "japanese.srt"
REPORT_OUT = OUTPUT_DIR / "timestamp_check_report.csv"
SEGMENTS_OUT = OUTPUT_DIR / "subtitle_segments.json"
LOG_OUT = OUTPUT_DIR / "process_log.txt"


class UserFacingError(Exception):
    pass


@dataclass
class ReportRow:
    level: str
    utterance_id: str
    word_index: str
    issue: str
    detail: str
    action: str


@dataclass
class Word:
    word: str
    start: float
    end: float
    confidence: float | None = None


@dataclass
class Utterance:
    utterance_id: int
    speaker: str
    start: float
    end: float
    text: str
    confidence: float | None
    words: list[Word]


@dataclass
class SubtitleSegment:
    utterance_id: int
    start: float
    end: float
    display_start: float
    display_end: float
    english: str
    japanese: str
    lead_time: float


def main() -> int:
    global OUTPUT_DIR, VIDEO_OUT, ASS_OUT, ENG_SRT_OUT, JPN_SRT_OUT, REPORT_OUT, SEGMENTS_OUT, LOG_OUT

    parser = argparse.ArgumentParser(
        description="Create an overlapping-practice video with synced English/Japanese subtitles."
    )
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT_DIR), help="Input folder used for auto-detection.")
    parser.add_argument("--audio", help="Audio file path (.wav/.mp3/.m4a).")
    parser.add_argument("--timestamps", help="Gemini word timestamp JSON path.")
    parser.add_argument("--script", help="English/Japanese script path (.csv/.xlsx/.json/.docx).")
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR), help="Output folder.")
    parser.add_argument("--background", default="#14171d", help="Video background color.")
    parser.add_argument("--font", default=None, help="Subtitle font name. Defaults to Meiryo/Yu Gothic if found.")
    parser.add_argument("--skip-video", action="store_true", help="Generate reports/subtitle files only.")
    args = parser.parse_args()

    OUTPUT_DIR = Path(args.output_dir)
    VIDEO_OUT = OUTPUT_DIR / "output_overlap_lesson.mp4"
    ASS_OUT = OUTPUT_DIR / "output_subtitles.ass"
    ENG_SRT_OUT = OUTPUT_DIR / "english.srt"
    JPN_SRT_OUT = OUTPUT_DIR / "japanese.srt"
    REPORT_OUT = OUTPUT_DIR / "timestamp_check_report.csv"
    SEGMENTS_OUT = OUTPUT_DIR / "subtitle_segments.json"
    LOG_OUT = OUTPUT_DIR / "process_log.txt"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    log_lines: list[str] = []
    report: list[ReportRow] = []

    try:
        audio_path, timestamps_path, script_path = resolve_inputs(args)
        log_lines.append(f"audio={audio_path}")
        log_lines.append(f"timestamps={timestamps_path}")
        log_lines.append(f"script={script_path}")

        ensure_ffmpeg_available()
        duration = get_audio_duration(audio_path)
        log_lines.append(f"audio_duration={duration:.3f}")

        raw = load_json(timestamps_path)
        utterances = parse_and_validate_timestamps(raw, duration, report)
        script_pairs = load_script_pairs(script_path, report)
        segments = build_subtitle_segments(utterances, script_pairs, report)

        write_report(report)
        write_segments(segments)
        write_ass(segments, duration, args.font or choose_font())
        write_srt(segments, ENG_SRT_OUT, "english")
        write_srt(segments, JPN_SRT_OUT, "japanese")

        if not args.skip_video:
            make_video(audio_path, duration, args.background)

        warnings = sum(1 for r in report if r.level.upper() in {"WARNING", "ERROR"})
        log_lines.extend(
            [
                f"subtitle_segments={len(segments)}",
                f"warnings_or_errors={warnings}",
                f"video={VIDEO_OUT if not args.skip_video else 'skipped'}",
                f"ass={ASS_OUT}",
                f"english_srt={ENG_SRT_OUT}",
                f"japanese_srt={JPN_SRT_OUT}",
                f"report={REPORT_OUT}",
                f"segments={SEGMENTS_OUT}",
            ]
        )
        write_log(log_lines)
        print(f"Done. Video: {VIDEO_OUT}" if not args.skip_video else "Done. Video generation skipped.")
        print(f"Warnings/errors: {warnings}. Report: {REPORT_OUT}")
        return 0
    except Exception as exc:
        report.append(ReportRow("ERROR", "", "", "process_failed", str(exc), "Check input paths and report."))
        write_report(report)
        log_lines.append(f"ERROR={exc}")
        write_log(log_lines)
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def resolve_inputs(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    input_dir = Path(args.input_dir)
    if not input_dir.exists() and not (args.audio and args.timestamps and args.script):
        raise UserFacingError(
            f"Input folder not found: {input_dir}. Create it or specify --audio --timestamps --script."
        )

    audio = Path(args.audio) if args.audio else auto_detect(input_dir, AUDIO_EXTS, "audio")
    timestamps = Path(args.timestamps) if args.timestamps else auto_detect(input_dir, {".json"}, "timestamps JSON")
    script = Path(args.script) if args.script else auto_detect_script(input_dir, timestamps)

    for label, path in [("audio", audio), ("timestamps", timestamps), ("script", script)]:
        if not path.exists():
            raise UserFacingError(f"{label} file not found: {path}")

    if audio.suffix.lower() not in AUDIO_EXTS:
        raise UserFacingError(f"Unsupported audio extension: {audio.suffix}")
    if timestamps.suffix.lower() != ".json":
        raise UserFacingError("Timestamp file must be .json")
    if script.suffix.lower() not in SCRIPT_EXTS:
        raise UserFacingError(f"Unsupported script extension: {script.suffix}")
    return audio, timestamps, script


def auto_detect(input_dir: Path, exts: set[str], label: str) -> Path:
    candidates = [p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in exts]
    if not candidates:
        raise UserFacingError(f"No {label} file found in {input_dir}. Specify it with a command-line argument.")
    if len(candidates) > 1:
        names = ", ".join(str(p) for p in candidates)
        raise UserFacingError(f"Multiple {label} files found: {names}. Specify the target file explicitly.")
    return candidates[0]


def auto_detect_script(input_dir: Path, timestamps_path: Path) -> Path:
    candidates = [
        p for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SCRIPT_EXTS and p.resolve() != timestamps_path.resolve()
    ]
    if not candidates:
        raise UserFacingError("No script file found in input. Specify it with --script.")
    priority = {".csv": 0, ".json": 1, ".xlsx": 2, ".docx": 3}
    candidates.sort(key=lambda p: (priority.get(p.suffix.lower(), 99), p.name.lower()))
    top_priority = priority.get(candidates[0].suffix.lower(), 99)
    top = [p for p in candidates if priority.get(p.suffix.lower(), 99) == top_priority]
    if len(top) > 1:
        names = ", ".join(str(p) for p in top)
        raise UserFacingError(f"Multiple script files found with same priority: {names}. Specify one with --script.")
    return candidates[0]


def ensure_ffmpeg_available() -> None:
    if not shutil.which("ffmpeg"):
        raise UserFacingError("ffmpeg was not found. Install FFmpeg and make sure ffmpeg is in PATH.")
    if not shutil.which("ffprobe"):
        raise UserFacingError("ffprobe was not found. Install FFmpeg and make sure ffprobe is in PATH.")


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(result.stdout.strip())


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise UserFacingError(f"Invalid JSON: {path} line {exc.lineno} column {exc.colno}: {exc.msg}") from exc


def parse_and_validate_timestamps(raw: Any, audio_duration: float, report: list[ReportRow]) -> list[Utterance]:
    if not isinstance(raw, list):
        raise UserFacingError("Timestamp JSON root must be a list of utterances.")

    utterances: list[Utterance] = []
    previous_end = -1.0
    expected_id: int | None = None

    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            report.append(ReportRow("ERROR", str(idx + 1), "", "invalid_utterance", "Item is not an object.", "Fix JSON."))
            continue

        uid = int(item.get("utterance_id", idx + 1))
        if expected_id is None:
            expected_id = uid
        elif uid != expected_id:
            report.append(ReportRow("WARNING", str(uid), "", "utterance_id_not_sequential", f"Expected {expected_id}, got {uid}.", "Review numbering."))
        expected_id = uid + 1

        start = to_float(item.get("start"), f"utterance {uid} start")
        end = to_float(item.get("end"), f"utterance {uid} end")
        text = str(item.get("text", "")).strip()
        confidence = optional_float(item.get("confidence"))
        raw_words = item.get("words")
        if not isinstance(raw_words, list) or not raw_words:
            report.append(ReportRow("ERROR", str(uid), "", "missing_words", "words is missing or empty.", "Regenerate timestamps."))
            continue

        words: list[Word] = []
        for w_idx, raw_word in enumerate(raw_words):
            if not isinstance(raw_word, dict):
                report.append(ReportRow("ERROR", str(uid), str(w_idx), "invalid_word", "Word item is not an object.", "Fix JSON."))
                continue
            word_text = str(raw_word.get("word", "")).strip()
            if "start" not in raw_word or "end" not in raw_word:
                report.append(ReportRow("ERROR", str(uid), str(w_idx), "missing_word_time", f"word={word_text}", "Regenerate timestamps."))
                continue
            w_start = to_float(raw_word.get("start"), f"utterance {uid} word {w_idx} start")
            w_end = to_float(raw_word.get("end"), f"utterance {uid} word {w_idx} end")
            if w_start > w_end:
                report.append(ReportRow("ERROR", str(uid), str(w_idx), "word_time_reversed", f"{w_start}>{w_end} word={word_text}", "Fix timestamps."))
            if is_symbol_only(word_text):
                report.append(ReportRow("INFO", str(uid), str(w_idx), "symbol_only_word", word_text, "Will attach naturally during subtitle split."))
            conf = optional_float(raw_word.get("confidence"))
            if conf is not None and conf < 0.75:
                report.append(ReportRow("WARNING", str(uid), str(w_idx), "low_word_confidence", f"{word_text}: {conf}", "Review transcript/timing."))
            words.append(Word(word_text, max(0.0, w_start), max(0.0, w_end), conf))

        if not words:
            continue

        first_word_start = words[0].start
        last_word_end = max(w.end for w in words)
        if start > end:
            report.append(ReportRow("ERROR", str(uid), "", "utterance_time_reversed", f"{start}>{end}", "Fix timestamps."))
        if start > first_word_start:
            report.append(ReportRow("WARNING", str(uid), "", "utterance_start_after_words", f"utterance={start}, first_word={first_word_start}", "Auto-corrected to first word start."))
            start = first_word_start
        if end < last_word_end:
            report.append(ReportRow("WARNING", str(uid), "", "utterance_end_before_words", f"utterance={end}, last_word={last_word_end}", "Auto-corrected to last word end."))
            end = last_word_end
        if end > audio_duration:
            over = end - audio_duration
            if over <= 1.0:
                report.append(ReportRow("WARNING", str(uid), "", "utterance_exceeds_audio", f"end={end}, duration={audio_duration}", "Auto-clamped to audio duration."))
                end = audio_duration
                for word in words:
                    if word.end > audio_duration:
                        word.end = audio_duration
                    if word.start > audio_duration:
                        word.start = audio_duration
            else:
                report.append(ReportRow("ERROR", str(uid), "", "utterance_far_beyond_audio", f"end={end}, duration={audio_duration}", "Review wrong audio or timestamps."))

        if start < previous_end - 0.05:
            report.append(ReportRow("WARNING", str(uid), "", "utterance_overlap", f"previous_end={previous_end}, start={start}", "Review overlap."))
        previous_end = max(previous_end, end)

        if abs(start - first_word_start) > 0.75 or abs(end - last_word_end) > 0.75:
            report.append(ReportRow("WARNING", str(uid), "", "utterance_word_boundary_mismatch", f"utt=({start},{end}) words=({first_word_start},{last_word_end})", "Review boundary mismatch."))

        for w_idx, word in enumerate(words):
            if word.end > end + 0.05:
                report.append(ReportRow("WARNING", str(uid), str(w_idx), "word_exceeds_utterance_end", f"{word.word}: {word.end}>{end}", "Utterance end was adjusted where possible."))
            if word.start < start - 0.25:
                report.append(ReportRow("WARNING", str(uid), str(w_idx), "word_before_utterance_start", f"{word.word}: {word.start}<{start}", "Review timestamps."))

        if confidence is not None and confidence < 0.75:
            report.append(ReportRow("WARNING", str(uid), "", "low_utterance_confidence", str(confidence), "Review transcript."))

        joined_words = normalize_text_for_compare(" ".join(w.word for w in words))
        normalized_text = normalize_text_for_compare(text)
        if normalized_text and joined_words and similarity_ratio(normalized_text, joined_words) < 0.72:
            report.append(ReportRow("WARNING", str(uid), "", "text_words_mismatch", f"text='{text}' words='{joined_words}'", "Review text vs words."))

        utterances.append(
            Utterance(uid, str(item.get("speaker", "")), start, end, text, confidence, words)
        )

    if not utterances:
        raise UserFacingError("No valid utterances found in timestamp JSON.")
    return utterances


def load_script_pairs(path: Path, report: list[ReportRow]) -> list[tuple[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_script_csv(path)
    if suffix == ".json":
        return load_script_json(path)
    if suffix == ".xlsx":
        return load_script_xlsx(path, report)
    if suffix == ".docx":
        return load_script_docx(path)
    raise UserFacingError(f"Unsupported script format: {suffix}")


def load_script_csv(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample) if sample.strip() else csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        if reader.fieldnames:
            english_key, japanese_key = detect_columns(reader.fieldnames)
            if english_key and japanese_key:
                for row in reader:
                    rows.append((str(row.get(english_key, "")).strip(), str(row.get(japanese_key, "")).strip()))
                return clean_pairs(rows)
        f.seek(0)
        plain = csv.reader(f, dialect=dialect)
        for row in plain:
            if len(row) >= 2:
                rows.append((row[0].strip(), row[1].strip()))
    return clean_pairs(rows)


def load_script_json(path: Path) -> list[tuple[str, str]]:
    data = load_json(path)
    rows: list[tuple[str, str]] = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                english = first_value(item, ["english", "en", "text", "sentence", "英文"])
                japanese = first_value(item, ["japanese", "ja", "translation", "日本語", "和訳"])
                rows.append((english, japanese))
            elif isinstance(item, list) and len(item) >= 2:
                rows.append((str(item[0]), str(item[1])))
    elif isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, str):
                rows.append((str(key), value))
            elif isinstance(value, dict):
                english = first_value(value, ["english", "en", "text", "sentence", "英文"]) or str(key)
                japanese = first_value(value, ["japanese", "ja", "translation", "日本語", "和訳"])
                rows.append((english, japanese))
    return clean_pairs(rows)


def load_script_xlsx(path: Path, report: list[ReportRow]) -> list[tuple[str, str]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise UserFacingError("Reading .xlsx requires openpyxl. Install it with: pip install openpyxl") from exc

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    values = list(ws.iter_rows(values_only=True))
    if not values:
        return []
    header = [str(v or "").strip() for v in values[0]]
    english_idx = japanese_idx = None
    if any(header):
        english_key, japanese_key = detect_columns(header)
        if english_key and japanese_key:
            english_idx = header.index(english_key)
            japanese_idx = header.index(japanese_key)
            values = values[1:]
    if english_idx is None or japanese_idx is None:
        english_idx, japanese_idx = 0, 1
        report.append(ReportRow("INFO", "", "", "xlsx_column_guess", "Using first two columns as English/Japanese.", "Add headers for better detection."))
    rows = []
    for row in values:
        if len(row) > max(english_idx, japanese_idx):
            rows.append((str(row[english_idx] or "").strip(), str(row[japanese_idx] or "").strip()))
    return clean_pairs(rows)


def load_script_docx(path: Path) -> list[tuple[str, str]]:
    texts: list[str] = []
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    for para in root.findall(".//w:p", ns):
        parts = [node.text or "" for node in para.findall(".//w:t", ns)]
        text = unescape("".join(parts)).strip()
        if text:
            texts.append(text)
    return pair_docx_lines(texts)


def pair_docx_lines(lines: list[str]) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if contains_ascii_words(line) and i + 1 < len(lines):
            rows.append((line, lines[i + 1].strip()))
            i += 2
        elif "\t" in line:
            left, right = line.split("\t", 1)
            rows.append((left.strip(), right.strip()))
            i += 1
        else:
            i += 1
    return clean_pairs(rows)


def build_subtitle_segments(
    utterances: list[Utterance],
    script_pairs: list[tuple[str, str]],
    report: list[ReportRow],
) -> list[SubtitleSegment]:
    japanese_by_uid: dict[int, str] = {}
    unused_pairs = script_pairs[:]
    for utt in utterances:
        best_index = find_best_script_match(utt.text, unused_pairs)
        if best_index is not None:
            japanese_by_uid[utt.utterance_id] = unused_pairs[best_index][1]
            unused_pairs.pop(best_index)
        else:
            japanese_by_uid[utt.utterance_id] = ""
            report.append(ReportRow("WARNING", str(utt.utterance_id), "", "missing_japanese", utt.text, "Japanese subtitle left blank."))

    segments: list[SubtitleSegment] = []
    for utt in utterances:
        groups = split_words_into_groups(utt.words)
        japanese_chunks = split_japanese(japanese_by_uid.get(utt.utterance_id, ""), len(groups))
        for idx, group in enumerate(groups):
            words = [w for w in group if w.word.strip()]
            if not words:
                continue
            english = format_english_words(words)
            start = words[0].start
            end = max(w.end for w in words)
            if end <= start:
                end = start + 0.2
            lead = lead_time_for_word_count(len([w for w in words if not is_symbol_only(w.word)]))
            display_start = max(0.0, start - lead)
            display_end = end
            if display_end <= display_start:
                display_end = min(end + 0.2, start + 0.6)
            segments.append(
                SubtitleSegment(
                    utterance_id=utt.utterance_id,
                    start=round(start, 3),
                    end=round(end, 3),
                    display_start=round(display_start, 3),
                    display_end=round(display_end, 3),
                    english=english,
                    japanese=japanese_chunks[idx] if idx < len(japanese_chunks) else japanese_by_uid.get(utt.utterance_id, ""),
                    lead_time=lead,
                )
            )
    segments.sort(key=lambda s: (s.display_start, s.end))
    return segments


def split_words_into_groups(words: list[Word]) -> list[list[Word]]:
    groups: list[list[Word]] = []
    current: list[Word] = []
    real_count = 0

    for i, word in enumerate(words):
        token = word.word.strip()
        if not token:
            continue
        current.append(word)
        if not is_symbol_only(token):
            real_count += 1

        next_word = words[i + 1] if i + 1 < len(words) else None
        strong_break = bool(re.search(r"[.!?;:]$", token))
        soft_break = bool(re.search(r"[,、]$", token)) or normalize_token(token) in {
            "and", "but", "so", "because", "when", "if", "then", "though", "although", "while", "or"
        }
        long_enough = real_count >= 8
        too_long = real_count >= 14
        gap_break = bool(next_word and next_word.start - word.end >= 0.45 and real_count >= 5)
        should_break = too_long or (long_enough and (strong_break or soft_break or gap_break))

        if should_break:
            groups.append(current)
            current = []
            real_count = 0

    if current:
        if groups and sum(1 for w in current if not is_symbol_only(w.word)) <= 2:
            groups[-1].extend(current)
        else:
            groups.append(current)
    return groups


def split_japanese(text: str, parts: int) -> list[str]:
    text = normalize_space(text)
    if parts <= 1 or not text:
        return [text] * max(parts, 1)
    chunks = re.split(r"(?<=[。！？!?])\s*|[、,]\s*", text)
    chunks = [c.strip() for c in chunks if c.strip()]
    if len(chunks) >= parts:
        return balance_chunks(chunks, parts)
    wrapped = textwrap.wrap(text, width=max(14, math.ceil(len(text) / parts)), break_long_words=False)
    wrapped = [w.strip() for w in wrapped if w.strip()]
    if len(wrapped) >= parts:
        return balance_chunks(wrapped, parts)
    return [text for _ in range(parts)]


def balance_chunks(chunks: list[str], parts: int) -> list[str]:
    buckets = ["" for _ in range(parts)]
    for idx, chunk in enumerate(chunks):
        target = min(range(parts), key=lambda i: len(buckets[i]) + abs(i - idx * parts / max(len(chunks), 1)) * 6)
        buckets[target] = (buckets[target] + " " + chunk).strip()
    return [b or chunks[-1] for b in buckets]


def write_ass(segments: list[SubtitleSegment], duration: float, font: str) -> None:
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {VIDEO_W}
PlayResY: {VIDEO_H}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Japanese,{font},40,&H00FFFFFF,&H00FFFFFF,&H00111111,&H99000000,0,0,0,0,100,100,0,0,3,2,0,2,80,80,145,1
Style: English,{font},54,&H00FFFFFF,&H00FFFFFF,&H00000000,&HAA000000,1,0,0,0,100,100,0,0,3,2,0,2,70,70,72,1
Style: Time,{font},24,&H00D8DDE7,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,0,0,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for seg in segments:
        start = ass_time(seg.display_start)
        end = ass_time(seg.display_end)
        japanese = ass_escape(wrap_ass_text(seg.japanese, 24))
        english = ass_escape(wrap_ass_text(seg.english, 32))
        if japanese:
            lines.append(f"Dialogue: 1,{start},{end},Japanese,,0,0,0,,{japanese}\n")
        if english:
            lines.append(f"Dialogue: 2,{start},{end},English,,0,0,0,,{english}\n")

    # Time readout is generated once per second to avoid depending on drawtext font paths.
    total = format_clock(duration)
    for sec in range(0, math.ceil(duration) + 1):
        lines.append(
            f"Dialogue: 3,{ass_time(sec)},{ass_time(min(sec + 1, duration))},Time,,0,0,0,,"
            f"{format_clock(sec)} / {total}\n"
        )
    ASS_OUT.write_text("".join(lines), encoding="utf-8")


def make_video(audio_path: Path, duration: float, background: str) -> None:
    ass_path = ASS_OUT.resolve()
    video_path = VIDEO_OUT.resolve()
    audio = str(audio_path.resolve())
    escaped_ass = escape_filter_path(str(ass_path))
    bar_w = 1000
    bar_h = 10
    bar_x = (VIDEO_W - bar_w) // 2
    bar_y = VIDEO_H - 25
    fg_expr = f"if(gte(t,{duration:.3f}),{bar_w},t/{duration:.6f}*{bar_w})"
    filter_complex = (
        f"color=c={background}:s={VIDEO_W}x{VIDEO_H}:r={FPS}:d={duration:.3f},format=yuv420p,"
        f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=white@0.18:t=fill,"
        f"drawbox=x={bar_x}:y={bar_y}:w='{fg_expr}':h={bar_h}:color=white@0.95:t=fill,"
        f"ass='{escaped_ass}'"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", filter_complex,
        "-i", audio,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise UserFacingError(f"FFmpeg video generation failed: {result.stderr[-2000:]}")


def write_srt(segments: list[SubtitleSegment], path: Path, field: str) -> None:
    lines: list[str] = []
    for idx, seg in enumerate(segments, 1):
        text = getattr(seg, field).strip()
        if not text:
            continue
        lines.extend(
            [
                str(idx),
                f"{srt_time(seg.display_start)} --> {srt_time(seg.display_end)}",
                text,
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def write_report(rows: list[ReportRow]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with REPORT_OUT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["level", "utterance_id", "word_index", "issue", "detail", "action"])
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def write_segments(segments: list[SubtitleSegment]) -> None:
    SEGMENTS_OUT.write_text(
        json.dumps([asdict(s) for s in segments], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_log(lines: list[str]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def choose_font() -> str:
    win_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if (win_fonts / "meiryo.ttc").exists():
        return "Meiryo"
    if (win_fonts / "YuGothM.ttc").exists():
        return "Yu Gothic"
    return "Arial"


def detect_columns(fieldnames: Iterable[str]) -> tuple[str | None, str | None]:
    fields = [str(f).strip() for f in fieldnames]
    english_candidates = {"english", "en", "text", "sentence", "script", "英文", "英語"}
    japanese_candidates = {"japanese", "ja", "translation", "meaning", "日本語", "和訳", "訳"}
    english = next((f for f in fields if f.lower() in english_candidates or f in english_candidates), None)
    japanese = next((f for f in fields if f.lower() in japanese_candidates or f in japanese_candidates), None)
    return english, japanese


def clean_pairs(rows: list[tuple[str, str]]) -> list[tuple[str, str]]:
    cleaned = []
    for english, japanese in rows:
        english = normalize_space(str(english))
        japanese = normalize_space(str(japanese))
        if english or japanese:
            cleaned.append((english, japanese))
    return cleaned


def find_best_script_match(text: str, pairs: list[tuple[str, str]]) -> int | None:
    if not pairs:
        return None
    target = normalize_text_for_compare(text)
    best_idx = None
    best_score = 0.0
    for idx, (english, _japanese) in enumerate(pairs):
        score = similarity_ratio(target, normalize_text_for_compare(english))
        if target and normalize_text_for_compare(english) in target:
            score += 0.1
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score >= 0.55 else None


def first_value(item: dict[str, Any], keys: list[str]) -> str:
    lower_map = {str(k).lower(): v for k, v in item.items()}
    for key in keys:
        if key in item:
            return str(item[key]).strip()
        if key.lower() in lower_map:
            return str(lower_map[key.lower()]).strip()
    return ""


def format_english_words(words: list[Word]) -> str:
    text = ""
    for word in words:
        token = word.word.strip()
        if not token:
            continue
        if is_symbol_only(token) or re.match(r"^[,.;:!?%)\]}]+$", token):
            text = text.rstrip() + token
        elif re.match(r"^['’][a-zA-Z]+$", token):
            text = text.rstrip() + token
        elif text.endswith(("(", "[", "{", "“", '"')):
            text += token
        else:
            text += (" " if text else "") + token
    return normalize_space(text)


def lead_time_for_word_count(count: int) -> float:
    if count <= 5:
        return 0.35
    if count <= 10:
        return 0.50
    return 0.65


def ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", r"\N")


def wrap_ass_text(text: str, width: int) -> str:
    if not text:
        return ""
    if contains_cjk(text):
        return "\n".join(textwrap.wrap(text, width=width, break_long_words=True))
    return "\n".join(textwrap.wrap(text, width=width, break_long_words=False))


def ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        s += 1
        cs -= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def srt_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    if ms >= 1000:
        s += 1
        ms -= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def to_float(value: Any, label: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise UserFacingError(f"Invalid numeric value for {label}: {value}") from exc


def optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def normalize_text_for_compare(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s'’]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_token(text: str) -> str:
    return re.sub(r"[^\w'’]", "", text.lower())


def similarity_ratio(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    try:
        from difflib import SequenceMatcher
        return SequenceMatcher(None, a, b).ratio()
    except Exception:
        aset = set(a.split())
        bset = set(b.split())
        return len(aset & bset) / max(len(aset | bset), 1)


def is_symbol_only(text: str) -> bool:
    return bool(text) and not re.search(r"[A-Za-z0-9一-龯ぁ-んァ-ヶ]", text)


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[一-龯ぁ-んァ-ヶ]", text))


def contains_ascii_words(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]{2,}", text))


def escape_filter_path(path: str) -> str:
    # FFmpeg filter arguments need backslashes, colons, and apostrophes escaped.
    return path.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


if __name__ == "__main__":
    raise SystemExit(main())
