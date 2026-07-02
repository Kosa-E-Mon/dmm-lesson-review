$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$python = "C:\Users\masat\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

$lessonAudio = Get-ChildItem -LiteralPath $PSScriptRoot -File -Filter "*.mp3" |
    Where-Object { $_.Name -ne "current_lesson.mp3" } |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if (-not $lessonAudio) {
    throw "No lesson .mp3 file was found in this folder."
}

Write-Host "Using latest lesson audio: $($lessonAudio.Name)"
Copy-Item -LiteralPath $lessonAudio.FullName -Destination (Join-Path $PSScriptRoot "current_lesson.mp3") -Force

$needsTranscription = $true
if (Test-Path -LiteralPath ".\lesson_transcript_segments.json") {
    $check = @'
import json
import sys
from pathlib import Path

transcript = Path("lesson_transcript_segments.json")
audio = Path(sys.argv[1]).resolve()
try:
    data = json.loads(transcript.read_text(encoding="utf-8"))
    source = Path(data.get("source", "")).resolve()
    print("SKIP" if source == audio and data.get("segments") else "RUN")
except Exception:
    print("RUN")
'@ | & $python - "$($lessonAudio.FullName)"
    if ($check -match "SKIP") {
        $needsTranscription = $false
    }
}

if ($needsTranscription) {
    Write-Host "Transcribing latest lesson audio..."
    & $python ".\transcribe_lesson.py" "$($lessonAudio.FullName)"
    if ($LASTEXITCODE -ne 0) {
        throw "Transcription failed. See the error above."
    }
} else {
    Write-Host "Transcript is already up to date. Skipping transcription."
}

Write-Host "Generating review content and flashcards..."
& $python ".\generate_review_content.py"
if ($LASTEXITCODE -ne 0) {
    throw "Review content generation failed. See the error above."
}

Write-Host "Generating review video with Edge Neural TTS..."
@'
from pathlib import Path
import build_review_video
from build_flashcard_exports import main as build_flashcards

build_review_video.write_markdown(Path("lesson_transcript_segments.json"))
build_flashcards()
build_review_video.make_video()
print("DONE: generated_review_video.mp4")
'@ | & $python -
if ($LASTEXITCODE -ne 0) {
    throw "Video generation failed. See the error above."
}

Write-Host "Finished."
