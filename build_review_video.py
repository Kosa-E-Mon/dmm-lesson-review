from __future__ import annotations

import csv
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import wave
from pathlib import Path

sys.path.insert(0, str(Path("tts_runtime_fresh2")))
sys.path.insert(1, str(Path("_edge_tts_deps")))
sys.path.insert(2, str(Path("_pydeps")))

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(".").resolve()
BUILD = ROOT / "_review_build"
BUILD.mkdir(exist_ok=True)

W, H = 1280, 720
FPS = 30


def resolve_ffmpeg() -> str:
    installed = shutil.which("ffmpeg")
    if installed:
        return installed
    bundled = ROOT / "tts_runtime_fresh2" / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v7.1.exe"
    return str(bundled)


FFMPEG = resolve_ffmpeg()


CONTENT = {
    "lesson_title": "DMM Lesson Review - Earthquakes, Tsunami Safety, and Japan's Geology",
    "target_level": "National Government Licensed Guide Interpreter",
    "speaker_policy": {
        "default_tutor_label": "Tutor",
        "student_label": "Masato",
        "rule": "Use the supplied tutor name when available. If no tutor name is supplied, use Tutor instead of inventing a personal name.",
    },
    "slide_policy": {
        "opening": "Start with a visible title slide and subtitles; do not begin on a dark or blank screen.",
        "section_breaks": "Insert a section title slide before each of the four parts to create a clear pause.",
    },
    "voice_direction": {
        "teacher_voice_reference": "Use a clear, calm, slightly higher-pitched, measured delivery with a friendly lesson atmosphere. Do not describe or infer the speaker's gender.",
        "narration_style": "Calm, unhurried, precise pronunciation; short Japanese prompts; natural English at guide-interpreter practice speed.",
    },
    "source_summary": [
        "The lesson discussed a major earthquake in Mindanao and why distant earthquakes can still trigger tsunami warnings in Japan.",
        "Key points included the power of a 30 cm tsunami, the speed of tsunami waves, evacuation to higher ground, and coastal risk in Akita and the Sanriku area.",
        "The lesson also covered the Pacific Ring of Fire, trenches, volcanoes, hot springs, and how these topics can be explained to visitors.",
        "The later section touched on smartphone and TV warning systems and how warning sounds are used to alert the public.",
    ],
    "vocabulary": [
        {
            "id": 1,
            "phrase": "seismic activity",
            "japanese": "地震活動",
            "example_en": "Japan has frequent seismic activity because it lies along major tectonic boundaries.",
            "example_ja": "日本は主要なプレート境界に沿って位置しているため、地震活動が活発です。",
        },
        {
            "id": 2,
            "phrase": "Pacific Ring of Fire",
            "japanese": "環太平洋火山帯",
            "example_en": "The Pacific Ring of Fire explains why Japan has many earthquakes, volcanoes, and hot springs.",
            "example_ja": "環太平洋火山帯は、日本に地震、火山、温泉が多い理由を説明してくれます。",
        },
        {
            "id": 3,
            "phrase": "horseshoe-shaped area",
            "japanese": "馬蹄形の地域",
            "example_en": "The Pacific Ring of Fire is a horseshoe-shaped area around the Pacific Ocean.",
            "example_ja": "環太平洋火山帯は、太平洋を囲む馬蹄形の地域です。",
        },
        {
            "id": 4,
            "phrase": "tectonic boundary",
            "japanese": "プレート境界",
            "example_en": "Many earthquakes occur near tectonic boundaries where plates meet.",
            "example_ja": "多くの地震は、プレートが接するプレート境界付近で発生します。",
        },
        {
            "id": 5,
            "phrase": "ocean trench",
            "japanese": "海溝",
            "example_en": "An ocean trench can influence how fast a tsunami travels across the sea.",
            "example_ja": "海溝は、津波が海を進む速さに影響することがあります。",
        },
        {
            "id": 6,
            "phrase": "tsunami warning",
            "japanese": "津波警報",
            "example_en": "A tsunami warning may be issued even when the earthquake happened far from Japan.",
            "example_ja": "地震が日本から遠く離れた場所で起きても、津波警報が出されることがあります。",
        },
        {
            "id": 7,
            "phrase": "move to higher ground",
            "japanese": "高台へ避難する",
            "example_en": "If you are near the coast after a strong earthquake, move to higher ground immediately.",
            "example_ja": "強い地震の後に沿岸部にいる場合は、すぐ高台へ避難してください。",
        },
        {
            "id": 8,
            "phrase": "coastal area",
            "japanese": "沿岸部",
            "example_en": "Visitors in coastal areas should know the nearest evacuation route.",
            "example_ja": "沿岸部にいる旅行者は、最寄りの避難経路を知っておくべきです。",
        },
        {
            "id": 9,
            "phrase": "evacuation route",
            "japanese": "避難経路",
            "example_en": "A guide should point out the evacuation route before visiting a coastal viewpoint.",
            "example_ja": "ガイドは沿岸部の展望地を訪れる前に、避難経路を示すべきです。",
        },
        {
            "id": 10,
            "phrase": "evacuation drill",
            "japanese": "避難訓練",
            "example_en": "Some communities hold evacuation drills to remember past tsunami disasters.",
            "example_ja": "過去の津波災害を忘れないために、避難訓練を行う地域もあります。",
        },
        {
            "id": 11,
            "phrase": "hot spring resort",
            "japanese": "温泉地、温泉リゾート",
            "example_en": "Many hot spring resorts in Japan are connected to volcanic activity.",
            "example_ja": "日本の多くの温泉地は、火山活動と関係があります。",
        },
        {
            "id": 12,
            "phrase": "emergency alert system",
            "japanese": "緊急警報システム",
            "example_en": "Japan's emergency alert system sends warnings through smartphones and television.",
            "example_ja": "日本の緊急警報システムは、スマートフォンやテレビを通じて警報を伝えます。",
        },
        {
            "id": 13,
            "phrase": "aftershock",
            "japanese": "余震",
            "example_en": "After a major earthquake, aftershocks may continue for days or weeks.",
            "example_ja": "大きな地震の後、余震が数日から数週間続くことがあります。",
        },
        {
            "id": 14,
            "phrase": "explain without causing panic",
            "japanese": "不安をあおらずに説明する",
            "example_en": "A guide should explain safety information clearly without causing panic.",
            "example_ja": "ガイドは不安をあおらずに、安全情報を分かりやすく説明するべきです。",
        },
    ],
    "dialogue": [
        {
            "speaker": "Tutor",
            "english": "How would you explain Japan's frequent earthquakes to overseas visitors?",
            "japanese": "海外からの旅行者に、日本で地震が多い理由をどのように説明しますか。",
        },
        {
            "speaker": "Masato",
            "english": "I would say that Japan is located along the Pacific Ring of Fire, where many earthquakes and volcanoes occur.",
            "japanese": "日本は地震や火山が多い環太平洋火山帯に位置していると説明します。",
        },
        {
            "speaker": "Tutor",
            "english": "Can you connect that explanation to hot springs as a tourist attraction?",
            "japanese": "その説明を観光資源としての温泉につなげられますか。",
        },
        {
            "speaker": "Masato",
            "english": "Yes. Volcanic activity is one reason Japan has so many hot spring resorts.",
            "japanese": "はい。火山活動は、日本に多くの温泉地がある理由の一つです。",
        },
        {
            "speaker": "Tutor",
            "english": "If visitors are near the coast after a strong earthquake, what should they do?",
            "japanese": "強い地震の後、旅行者が沿岸部にいる場合はどうすべきですか。",
        },
        {
            "speaker": "Masato",
            "english": "They should move to higher ground immediately and follow official tsunami warnings.",
            "japanese": "すぐに高台へ避難し、公式の津波警報に従うべきです。",
        },
        {
            "speaker": "Tutor",
            "english": "Some visitors may think a thirty-centimeter tsunami is not dangerous.",
            "japanese": "30センチの津波は危険ではないと思う旅行者もいるかもしれません。",
        },
        {
            "speaker": "Masato",
            "english": "That is a misunderstanding. Even a low tsunami can create a current strong enough to knock people down.",
            "japanese": "それは誤解です。低い津波でも、人を倒すほど強い流れが生まれることがあります。",
        },
        {
            "speaker": "Tutor",
            "english": "How can a guide explain disaster preparedness without frightening the group?",
            "japanese": "ガイドは旅行者を怖がらせずに、防災についてどう説明できますか。",
        },
        {
            "speaker": "Masato",
            "english": "A guide should give calm, practical information, such as where the evacuation route is and what alert sounds mean.",
            "japanese": "避難経路の場所や警報音の意味など、落ち着いて実用的な情報を伝えるべきです。",
        },
    ],
    "speech": [
        {
            "id": 1,
            "english": "Japan is located along the Pacific Ring of Fire, a horseshoe-shaped area around the Pacific Ocean.",
            "japanese": "日本は、太平洋を囲む馬蹄形の地域である環太平洋火山帯に位置しています。",
        },
        {
            "id": 2,
            "english": "This geological setting explains why Japan has many earthquakes, volcanoes, and hot springs.",
            "japanese": "この地質的な環境が、日本に地震、火山、温泉が多い理由を説明しています。",
        },
        {
            "id": 3,
            "english": "For visitors, this topic can connect natural science with sightseeing, especially at hot spring resorts.",
            "japanese": "旅行者に対しては、この話題を自然科学と観光、特に温泉地の説明につなげることができます。",
        },
        {
            "id": 4,
            "english": "In coastal areas, however, guides should also explain tsunami safety in clear and practical terms.",
            "japanese": "一方、沿岸部では、ガイドは津波への安全対策も分かりやすく実用的に説明する必要があります。",
        },
        {
            "id": 5,
            "english": "Even a thirty-centimeter tsunami can create a powerful current, so visitors should never go to watch the waves.",
            "japanese": "30センチの津波でも強い流れが生まれるため、旅行者は決して波を見に行くべきではありません。",
        },
        {
            "id": 6,
            "english": "If a tsunami warning is issued, the safest response is to move to higher ground immediately.",
            "japanese": "津波警報が出た場合、最も安全な対応はすぐに高台へ避難することです。",
        },
        {
            "id": 7,
            "english": "In places such as Akita and the Sanriku coast, past tsunami disasters are part of local memory and disaster education.",
            "japanese": "秋田や三陸沿岸のような地域では、過去の津波災害が地域の記憶や防災教育の一部になっています。",
        },
        {
            "id": 8,
            "english": "A good guide explains these risks calmly, while helping visitors understand both the beauty and the danger of Japan's natural environment.",
            "japanese": "よいガイドは、これらの危険を落ち着いて説明しながら、日本の自然環境の美しさと危険性の両方を理解してもらいます。",
        },
        {
            "id": 9,
            "english": "Emergency alert systems on smartphones and television are designed to help people act quickly.",
            "japanese": "スマートフォンやテレビの緊急警報システムは、人々がすばやく行動できるように設計されています。",
        },
        {
            "id": 10,
            "english": "When guiding visitors, it is useful to explain what the alert sound means before an emergency happens.",
            "japanese": "旅行者を案内する際は、緊急時の前に警報音の意味を説明しておくと役立ちます。",
        },
    ],
    "translation_practice": [
        {
            "id": 1,
            "japanese": "日本は環太平洋火山帯に位置しているため、地震や火山、温泉が多い国です。",
            "english": "Japan is located along the Pacific Ring of Fire, so it has many earthquakes, volcanoes, and hot springs.",
            "pause_seconds": 5.0,
        },
        {
            "id": 2,
            "japanese": "この地質的な特徴は、温泉地を案内するときにも役立つ説明になります。",
            "english": "This geological feature is also a useful explanation when guiding visitors around hot spring resorts.",
            "pause_seconds": 6.0,
        },
        {
            "id": 3,
            "japanese": "沿岸部を案内する場合は、景色だけでなく避難経路も確認しておく必要があります。",
            "english": "When guiding visitors in a coastal area, you need to check not only the scenery but also the evacuation route.",
            "pause_seconds": 6.0,
        },
        {
            "id": 4,
            "japanese": "津波警報が出たら、波を見に行かず、すぐ高台へ避難してください。",
            "english": "If a tsunami warning is issued, do not go to watch the waves; move to higher ground immediately.",
            "pause_seconds": 6.5,
        },
        {
            "id": 5,
            "japanese": "30センチの津波でも、人が立っていられないほど強い流れを生み出すことがあります。",
            "english": "Even a thirty-centimeter tsunami can create a current strong enough to knock people down.",
            "pause_seconds": 6.0,
        },
        {
            "id": 6,
            "japanese": "秋田や三陸沿岸では、過去の津波災害が防災教育の重要な題材になっています。",
            "english": "In Akita and along the Sanriku coast, past tsunami disasters are important topics in disaster education.",
            "pause_seconds": 6.5,
        },
        {
            "id": 7,
            "japanese": "ガイドは旅行者を怖がらせるのではなく、落ち着いて実用的な安全情報を伝えるべきです。",
            "english": "A guide should give calm and practical safety information rather than frightening visitors.",
            "pause_seconds": 6.0,
        },
        {
            "id": 8,
            "japanese": "緊急警報の音の意味を事前に説明しておくと、旅行者は落ち着いて行動しやすくなります。",
            "english": "If you explain the meaning of emergency alert sounds in advance, visitors can act more calmly.",
            "pause_seconds": 6.5,
        },
        {
            "id": 9,
            "japanese": "海溝の深さは、津波が海を進む速さに影響することがあります。",
            "english": "The depth of an ocean trench can influence how fast a tsunami travels across the sea.",
            "pause_seconds": 6.0,
        },
        {
            "id": 10,
            "japanese": "日本の自然環境は美しい一方で、災害への備えも観光案内の大切な一部です。",
            "english": "Japan's natural environment is beautiful, but disaster preparedness is also an important part of guiding.",
            "pause_seconds": 6.5,
        },
    ],
}


def load_content() -> dict:
    content_path = Path("review_video_content.json")
    if content_path.exists():
        return json.loads(content_path.read_text(encoding="utf-8"))
    return CONTENT


CONTENT = load_content()


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothM.ttc",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size, index=0)
    return ImageFont.load_default()


def is_latin_token(token: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9]", token))


def is_cjk_token(token: str) -> bool:
    return bool(re.match(r"^[\u3040-\u30ff\u3400-\u9fff]", token))


def token_separator(left: str, right: str) -> str:
    if not left:
        return ""
    if right in {".", ",", ":", ";", "!", "?", ")", "]", "}", "%"}:
        return ""
    if left in {"(", "[", "{", "¥", "$"}:
        return ""
    if is_cjk_token(left) or is_cjk_token(right):
        return ""
    if is_latin_token(left) and is_latin_token(right):
        return " "
    return " "


def wrap_tokens(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.strip())
    return re.findall(r"[A-Za-z0-9]+(?:[\'’.-][A-Za-z0-9]+)*|[\u3040-\u30ff\u3400-\u9fff]|[^\s]", text)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    lines = []
    for para in text.split("\n"):
        para = re.sub(r"\s+", " ", para.strip())
        if not para:
            lines.append("")
            continue
        current = ""
        last_token = ""
        for token in wrap_tokens(para):
            sep = token_separator(last_token, token) if current else ""
            trial = token if not current else current + sep + token
            if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
                current = trial
                last_token = token
            else:
                if current:
                    lines.append(current.strip())
                current = token
                last_token = token
        if current:
            lines.append(current.strip())
    return lines


def line_height(font: ImageFont.FreeTypeFont) -> int:
    return font.size + 16


def fit_font_for_lines(draw: ImageDraw.ImageDraw, text: str, max_width: int, start_size: int, min_size: int, max_lines: int) -> ImageFont.FreeTypeFont:
    for size in range(start_size, min_size - 1, -2):
        font = get_font(size)
        if len(wrap_text(draw, text, font, max_width)) <= max_lines:
            return font
    return get_font(min_size)


def draw_slide(path: Path, part: str, counter: str, main: str, sub: str = "", footer: str = "", speaker: str = "") -> None:
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    green = (0, 112, 86)
    pale = (232, 244, 239)
    black = (28, 32, 32)
    gray = (94, 101, 105)
    blue = (36, 100, 170)
    draw.rectangle((0, 0, W, 86), fill=pale)
    draw.rectangle((0, 0, 14, H), fill=green)
    draw.text((44, 24), part, font=get_font(30), fill=green)
    counter_font = get_font(24)
    counter_width = draw.textbbox((0, 0), counter, font=counter_font)[2]
    draw.text((W - counter_width - 42, 26), counter, font=counter_font, fill=gray)
    if speaker:
        color = blue if speaker == "Tutor" else black
        draw.text((64, 126), speaker, font=get_font(32), fill=color)
        top = 178
    else:
        top = 132
    main_font = fit_font_for_lines(draw, main, W - 150, 48, 34, 5)
    sub_font = fit_font_for_lines(draw, sub, W - 160, 30, 24, 4) if sub else get_font(30)
    y = top
    for line in wrap_text(draw, main, main_font, W - 150):
        draw.text((72, y), line, font=main_font, fill=black)
        y += line_height(main_font)
    if sub:
        y += 28
        for line in wrap_text(draw, sub, sub_font, W - 160):
            draw.text((76, y), line, font=sub_font, fill=gray)
            y += sub_font.size + 12
    if footer:
        draw.rectangle((14, H - 78, W, H), fill=(248, 248, 248))
        draw.text((72, H - 52), footer, font=get_font(24), fill=green)
    img.save(path)


def draw_section_slide(path: Path, label: str, title: str, japanese: str, footer: str, accent: tuple[int, int, int]) -> None:
    img = Image.new("RGB", (W, H), (247, 247, 243))
    draw = ImageDraw.Draw(img)
    black = (28, 32, 32)
    gray = (95, 99, 103)
    light = tuple(min(255, int(c + (255 - c) * 0.82)) for c in accent)
    draw.rectangle((0, 0, W, 16), fill=accent)
    draw.rectangle((0, H - 16, W, H), fill=accent)
    draw.rectangle((88, 58, W - 88, H - 58), outline=(210, 210, 204), width=2)
    draw.rectangle((0, 16, 98, H - 16), fill=light)
    draw.rectangle((W - 112, H - 180, W, H - 16), fill=(232, 240, 238))
    draw.text((132, 98), label, font=get_font(27), fill=accent)

    title_font = fit_font_for_lines(draw, title, W - 280, 42, 32, 3)
    title_lines = wrap_text(draw, title, title_font, W - 280)
    title_block_h = len(title_lines) * title_font.size + max(0, len(title_lines) - 1) * 14
    y = 236 - title_block_h // 2
    for line in title_lines:
        line_width = draw.textbbox((0, 0), line, font=title_font)[2]
        draw.text(((W - line_width) // 2, y), line, font=title_font, fill=black)
        y += title_font.size + 14

    ja_font = fit_font_for_lines(draw, japanese, W - 320, 24, 20, 3)
    ja_lines = wrap_text(draw, japanese, ja_font, W - 320)
    y = 404
    for line in ja_lines[:3]:
        ja_width = draw.textbbox((0, 0), line, font=ja_font)[2]
        draw.text(((W - ja_width) // 2, y), line, font=ja_font, fill=gray)
        y += ja_font.size + 10

    footer_font = get_font(22)
    footer_lines = wrap_text(draw, footer, footer_font, W - 360)
    y = 548
    for line in footer_lines[:2]:
        footer_width = draw.textbbox((0, 0), line, font=footer_font)[2]
        draw.text(((W - footer_width) // 2, y), line, font=footer_font, fill=gray)
        y += footer_font.size + 8
    img.save(path)


def ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def synth_wav(text: str, out: Path, lang: str = "en", rate: int = -1) -> float:
    import edge_tts

    mp3 = out.with_suffix(".mp3")
    voice = "en-US-AriaNeural" if lang == "en" else "ja-JP-NanamiNeural"
    communicate = edge_tts.Communicate(
        text,
        voice,
        rate="-10%" if lang == "en" else "-6%",
        pitch="-2Hz",
        volume="+0%",
    )
    asyncio.run(communicate.save(str(mp3)))
    run([FFMPEG, "-y", "-i", str(mp3), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
    return wav_duration(out)


def synth_wav_windows(text: str, out: Path, lang: str = "en", rate: int = -1) -> None:
    text_file = out.with_suffix(".txt")
    raw_wav = out.with_suffix(".sapi.wav")
    text_file.write_text(text, encoding="utf-8")
    voice = "Microsoft Zira Desktop" if lang == "en" else "Microsoft Haruka Desktop"
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SelectVoice({ps_quote(voice)}); "
        f"$s.Rate = {rate}; "
        f"$text = Get-Content -LiteralPath {ps_quote(str(text_file))} -Raw -Encoding UTF8; "
        f"$s.SetOutputToWaveFile({ps_quote(str(raw_wav))}); "
        "$s.Speak($text); "
        "$s.Dispose();"
    )
    run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
    run([FFMPEG, "-y", "-i", str(raw_wav), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def silence_wav(out: Path, seconds: float) -> float:
    run([FFMPEG, "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", f"{seconds:.3f}", "-c:a", "pcm_s16le", str(out)])
    return seconds


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def concat_wavs(paths: list[Path], out: Path) -> None:
    lst = BUILD / "audio_concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in paths), encoding="utf-8")
    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])


def event(part: str, counter: str, main: str, sub: str, footer: str, audio: str | None, lang: str = "en", pause: float | None = None, speaker: str = "", layout: str = "content", accent: tuple[int, int, int] = (0, 112, 86)) -> dict:
    return {
        "part": part,
        "counter": counter,
        "main": main,
        "sub": sub,
        "footer": footer,
        "audio": audio,
        "lang": lang,
        "pause": pause,
        "speaker": speaker,
        "layout": layout,
        "accent": accent,
    }


def build_events() -> list[dict]:
    lesson_title = CONTENT["lesson_title"]
    opening_title = lesson_title
    opening_subtitle = " / ".join(CONTENT.get("source_summary", [])[:2])
    if lesson_title.startswith("DMM Lesson Review - "):
        opening_title = "DMM Lesson Review"
        opening_subtitle = lesson_title.replace("DMM Lesson Review - ", "", 1)
    if len(opening_subtitle) > 90:
        opening_subtitle = opening_subtitle[:87].rstrip() + "..."
    ev = [
        event("DMM Lesson Review", "Opening", opening_title, opening_subtitle, "Guide-interpreter level review", "Welcome. This review video covers useful expressions from today's lesson, with vocabulary, dialogue, speech practice, and translation practice.", "en", layout="section", accent=(0, 112, 86)),
    ]
    section_offset = 0
    ev.append(event("Vocabulary", "Section 1", "1. Useful Phrases and Vocabulary", "単語リスト", "Listen and repeat.", "Part one. Useful phrases and vocabulary. Listen and repeat.", "en", layout="section", accent=(0, 112, 86)))
    for item in CONTENT["vocabulary"]:
        c = f"Vocabulary / Word {item['id']:02d}"
        ev.append(event("Useful Phrases and Vocabulary", c, item["phrase"], "", "English -> Japanese -> English -> Example", item["phrase"], "en"))
        ev.append(event("Useful Phrases and Vocabulary", c, item["phrase"], item["japanese"], "Listen to the Japanese meaning.", None, "ja", 1.4))
        ev.append(event("Useful Phrases and Vocabulary", c, item["japanese"], "", "Japanese meaning", item["japanese"], "ja"))
        ev.append(event("Useful Phrases and Vocabulary", c, item["phrase"], item["japanese"], "Repeat the English phrase.", item["phrase"], "en"))
        ev.append(event("Useful Phrases and Vocabulary", c, item["example_en"], item["example_ja"], "Example sentence", item["example_en"], "en"))
        ev.append(event("Useful Phrases and Vocabulary", c, item["example_en"], item["example_ja"], "Silent repeat", None, "en", 2.8))
    dialogue_section = 2 + section_offset
    ev.append(event("Dialogue", f"Section {dialogue_section}", f"{dialogue_section}. Natural English Dialogue", "ネイティブ風会話", "Listen to the natural version.", f"Part {dialogue_section}. Natural English dialogue. Listen to the natural version.", "en", layout="section", accent=(40, 102, 135)))
    for i, item in enumerate(CONTENT["dialogue"], 1):
        ev.append(event("Natural English Dialogue", f"Dialogue / {item['speaker']} {i:02d}", item["english"], item["japanese"], "Natural conversation", item["english"], "en", speaker=item["speaker"]))
        ev.append(event("Natural English Dialogue", f"Dialogue / {item['speaker']} {i:02d}", item["english"], item["japanese"], "Short pause", None, "en", 1.6, speaker=item["speaker"]))
    speech_section = 3 + section_offset
    ev.append(event("Speech", f"Section {speech_section}", f"{speech_section}. Speech English Only", "英語のみスピーチ", "Listen first. Then practice reading aloud.", f"Part {speech_section}. Speech English only. Listen first, then practice reading aloud.", "en", layout="section", accent=(125, 91, 47)))
    for item in CONTENT["speech"]:
        c = f"Speech / Sentence {item['id']:02d}"
        ev.append(event("Speech English Only", c, item["english"], item["japanese"], "English only", item["english"], "en"))
        ev.append(event("Speech English Only", c, item["english"], item["japanese"], "Shadowing pause", None, "en", 1.6))
    translation_section = 4 + section_offset
    ev.append(event("Translation", f"Section {translation_section}", f"{translation_section}. Translation Practice", "反訳練習：日本語 -> 無音 -> 英語", "Say the English during the silent pause.", f"Part {translation_section}. Translation practice. Say the English during the silent pause.", "en", layout="section", accent=(102, 76, 145)))
    for item in CONTENT["translation_practice"]:
        c = f"Translation / Sentence {item['id']:02d}"
        ev.append(event("Translation Practice", c, item["japanese"], "", "Listen to Japanese.", item["japanese"], "ja"))
        ev.append(event("Translation Practice", c, item["japanese"], "", "Silent practice: say it in English.", None, "en", item["pause_seconds"]))
        ev.append(event("Translation Practice", c, item["english"], item["japanese"], "Check and repeat.", item["english"], "en"))
        ev.append(event("Translation Practice", c, item["english"], item["japanese"], "Review pause", None, "en", 2.0))
    ev.append(event("DMM Lesson Review", "Finish", "Great work.", "Review today's key phrases until they feel calm and automatic.", "End", "Great work. Practice today's key phrases until they feel calm and automatic.", "en"))
    return ev


def write_markdown(transcript_json: Path) -> None:
    data = json.loads(transcript_json.read_text(encoding="utf-8"))
    source = data.get("source", "lesson.mp3")
    summaries = CONTENT.get("source_summary") or []
    clean_summary = " ".join(summaries) if summaries else "This lesson review is based on the newest lesson audio in the folder."
    lines = [
        "# Lesson Transcript",
        "",
        f"- Source: `{source}`",
        f"- Detected language: {data.get('language')} ({data.get('language_probability'):.2f})",
        f"- Duration: {data.get('duration'):.2f} seconds",
        "",
        "## Clean Summary",
        "",
        clean_summary,
        "",
        "## Timestamped Transcript",
        "",
    ]
    for s in data["segments"]:
        lines.append(f"- [{s['start']:07.2f}-{s['end']:07.2f}] {s['text']}")
    Path("lesson_transcript.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    script = ["# Review Video Script", "", f"# {CONTENT['lesson_title']}", "", "## Voice Direction", "", CONTENT["voice_direction"]["teacher_voice_reference"], "", "## Structure", ""]
    script.extend([
        "1. Useful Phrases and Vocabulary: English phrase, pause, Japanese meaning, pause, repeat, example, shadowing pause.",
        "2. Natural English Dialogue: two-person guide-style exchange with short natural pauses.",
        "3. Speech English Only: connected guide explanation for listening and shadowing.",
        "4. Translation Practice: Japanese prompt, silent production time, English answer, repeat pause.",
        "",
        "## Content",
        "",
    ])
    script.append("### Vocabulary")
    for v in CONTENT["vocabulary"]:
        script.append(f"{v['id']:02d}. {v['phrase']} / {v['japanese']} / {v['example_en']}")
    script.append("\n### Dialogue")
    for d in CONTENT["dialogue"]:
        script.append(f"- {d['speaker']}: {d['english']} / {d['japanese']}")
    script.append("\n### Speech English Only")
    for s in CONTENT["speech"]:
        script.append(f"{s['id']:02d}. {s['english']} / {s['japanese']}")
    script.append("\n### Translation Practice")
    for t in CONTENT["translation_practice"]:
        script.append(f"{t['id']:02d}. JP: {t['japanese']}\n   EN: {t['english']}")
    Path("review_video_script.md").write_text("\n".join(script) + "\n", encoding="utf-8")
    if not Path("review_video_content.json").exists():
        Path("review_video_content.json").write_text(json.dumps(CONTENT, ensure_ascii=False, indent=2), encoding="utf-8")


def make_video() -> None:
    if BUILD.exists():
        for p in BUILD.iterdir():
            if p.is_file():
                p.unlink()
    events = build_events()
    audio_paths = []
    timeline = []
    start = 0.0
    for idx, e in enumerate(events, 1):
        img = BUILD / f"slide_{idx:04d}.png"
        wav = BUILD / f"audio_{idx:04d}.wav"
        if e.get("layout") == "section":
            draw_section_slide(img, e["part"], e["main"], e["sub"], e["footer"], e.get("accent", (0, 112, 86)))
        else:
            draw_slide(img, e["part"], e["counter"], e["main"], e["sub"], e["footer"], e.get("speaker", ""))
        if e["audio"]:
            dur = synth_wav(e["audio"], wav, e["lang"], rate=-1 if e["lang"] == "en" else 0)
            dur += 0.35
            pad = BUILD / f"pad_{idx:04d}.wav"
            silence_wav(pad, 0.35)
            merged = BUILD / f"merged_{idx:04d}.wav"
            lst = BUILD / f"merge_{idx:04d}.txt"
            lst.write_text(f"file '{wav.as_posix()}'\nfile '{pad.as_posix()}'\n", encoding="utf-8")
            run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(merged)])
            wav = merged
        else:
            dur = float(e["pause"])
            silence_wav(wav, dur)
        audio_paths.append(wav)
        timeline.append({
            "index": idx,
            "start_seconds": round(start, 3),
            "end_seconds": round(start + dur, 3),
            "duration_seconds": round(dur, 3),
            "part": e["part"],
            "counter": e["counter"],
            "screen_main": e["main"],
            "screen_sub": e["sub"],
            "audio_text": e["audio"] or "[silent pause]",
        })
        start += dur

    concat_wavs(audio_paths, BUILD / "narration.wav")
    frame_list = BUILD / "frames.txt"
    with frame_list.open("w", encoding="utf-8") as f:
        for row in timeline:
            f.write(f"file '{(BUILD / f'slide_{row['index']:04d}.png').as_posix()}'\n")
            f.write(f"duration {row['duration_seconds']:.3f}\n")
        f.write(f"file '{(BUILD / f'slide_{timeline[-1]['index']:04d}.png').as_posix()}'\n")

    run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(frame_list), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(BUILD / "slides.mp4")])
    run([FFMPEG, "-y", "-i", str(BUILD / "slides.mp4"), "-i", str(BUILD / "narration.wav"), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", "generated_review_video.mp4"])

    with Path("review_video_timeline.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(timeline[0].keys()))
        writer.writeheader()
        writer.writerows(timeline)


def main() -> None:
    write_markdown(Path("lesson_transcript_segments.json"))
    try:
        from build_flashcard_exports import main as build_flashcard_exports

        build_flashcard_exports()
    except Exception as exc:
        print(f"flashcard export skipped: {exc}")
    make_video()


if __name__ == "__main__":
    main()
