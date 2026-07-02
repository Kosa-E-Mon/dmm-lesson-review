from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(".").resolve()
sys.path.insert(0, str(ROOT / "transcribe_runtime"))
sys.path.insert(1, str(ROOT / "_pydeps"))


def resolve_model_dir() -> Path:
    snapshots = sorted((ROOT / "_models").glob("models--Systran--faster-whisper-small/snapshots/*"))
    for snapshot in snapshots:
        if (snapshot / "model.bin").exists():
            return snapshot
    raise FileNotFoundError("Local faster-whisper-small model was not found under _models.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe a lesson audio file with the local Whisper model.")
    parser.add_argument("audio", type=Path, help="Lesson audio file, for example an .mp3 file.")
    parser.add_argument("--output", type=Path, default=Path("lesson_transcript_segments.json"))
    args = parser.parse_args()

    if not args.audio.exists():
        raise FileNotFoundError(args.audio)

    from faster_whisper import WhisperModel

    model = WhisperModel(str(resolve_model_dir()), device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        str(args.audio),
        beam_size=5,
        vad_filter=True,
        word_timestamps=False,
    )

    rows = []
    for i, segment in enumerate(segments, 1):
        text = " ".join(segment.text.strip().split())
        if not text:
            continue
        rows.append(
            {
                "id": i,
                "start": round(float(segment.start), 3),
                "end": round(float(segment.end), 3),
                "text": text,
            }
        )

    payload = {
        "source": str(args.audio),
        "language": info.language,
        "language_probability": float(info.language_probability),
        "duration": float(info.duration),
        "segments": rows,
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {args.output} from {args.audio}")
    print(f"Detected language: {info.language} ({info.language_probability:.2f})")
    print(f"Duration: {info.duration:.2f}s, segments: {len(rows)}")


if __name__ == "__main__":
    main()
