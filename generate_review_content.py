from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path


def load_transcript(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def transcript_text(data: dict) -> str:
    return " ".join(segment.get("text", "") for segment in data.get("segments", []))


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def response_text(payload: dict) -> str:
    chunks: list[str] = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"} and content.get("text"):
                chunks.append(content["text"])
    if chunks:
        return "\n".join(chunks)
    if payload.get("output_text"):
        return str(payload["output_text"])
    raise ValueError("OpenAI response did not contain text output.")


def compact_transcript(data: dict, max_chars: int = 32000) -> str:
    rows = []
    for segment in data.get("segments", []):
        start = float(segment.get("start", 0))
        end = float(segment.get("end", 0))
        rows.append(f"[{start:07.2f}-{end:07.2f}] {segment.get('text', '').strip()}")
    text = "\n".join(rows)
    if len(text) <= max_chars:
        return text
    head = text[: max_chars // 2]
    tail = text[-max_chars // 2 :]
    return head + "\n...\n[transcript middle omitted for length]\n...\n" + tail


def learning_focus_notes() -> str:
    return """
Selection policy:
- Ignore routine greetings, self-introductions, audio checks, device trouble, and simple social phrases unless the learner clearly struggled to express them.
- Do not make cards or video sections for phrases such as "Nice to meet you", "How are you?", "Good afternoon", or other beginner-level greetings.
- Focus on the substantive lesson topic, especially explanations the learner may need for guide-interpreter English.
- Prefer topic-specific vocabulary and sentences over general classroom phrases.
- If the learner's wording is awkward, quietly convert the idea into natural English, but do not show the original awkward wording.
- Choose expressions that are worth repeating many times, not expressions the learner probably already knows.
- Treat the vocabulary section as "upgrade phrases", not a beginner word list.
- Avoid isolated easy words such as "museum", "travel", "snow", "food", "famous", "interesting", or "beautiful" unless they appear inside a more useful phrase.
- Prefer B2 to low-C1 chunks, collocations, and guide-style expressions that would help the learner sound more precise.
- Upgrade simple spoken ideas into slightly richer but still speakable English, for example "famous place" -> "a well-known local attraction" or "people can enjoy" -> "visitors can get a real sense of".
- Keep the expressions practical for repeated speaking practice; do not choose rare academic words.
""".strip()


def generate_ai_content(data: dict) -> dict:
    load_dotenv()
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")
    model = os.environ.get("OPENAI_MODEL", "gpt-5.4-mini").strip() or "gpt-5.4-mini"
    transcript = compact_transcript(data)
    prompt = f"""
You create concise English repetition training materials from a DMM English lesson transcript.

Goal:
- Target level: National Government Licensed Guide Interpreter English.
- Make the English natural, calm, practical, and useful for guiding overseas visitors.
- Raise the learner's speaking level gently: select expressions that are a little above the learner's current spoken output but still realistic to repeat aloud.
- Do NOT include a correction/explanation section.
- Do NOT show the learner's original awkward expressions.
- Keep the tempo close to a repeat-training video: vocabulary, natural dialogue, speech, translation practice.
- Exclude low-value greetings, introductions, connection checks, and very basic classroom phrases.
- Focus on the main topic of the lesson and the learner's useful but imperfect attempts to discuss that topic.
- In the vocabulary section, prioritize useful multi-word expressions, collocations, and sentence frames over single easy nouns.
- If a candidate phrase feels like beginner vocabulary, replace it with a more precise guide-interpreter expression based on the same topic.
- Use simple, clean JSON only. No markdown.

{learning_focus_notes()}

Return exactly this JSON shape:
{{
  "lesson_title": "DMM Lesson Review - ...",
  "target_level": "National Government Licensed Guide Interpreter",
  "learning_goal": {{
    "level": "National Government Licensed Guide Interpreter English",
    "focus": "...",
    "correction_style": "Naturalize the learner's spoken ideas quietly; show only polished practice sentences."
  }},
  "speaker_policy": {{
    "default_tutor_label": "Tutor",
    "student_label": "Masato",
    "rule": "Use Tutor and Masato unless the transcript clearly supplies another speaker name."
  }},
  "slide_policy": {{
    "opening": "Start with a visible title slide and subtitles; do not begin on a dark or blank screen.",
    "section_breaks": "Insert a section title slide before each of the four parts to create a clear pause."
  }},
  "voice_direction": {{
    "teacher_voice_reference": "Use a clear, calm, natural lesson-review voice.",
    "narration_style": "Calm, unhurried, precise pronunciation; short Japanese prompts; natural English at guide-interpreter practice speed."
  }},
  "source_summary": ["...", "..."],
  "vocabulary": [
    {{"id": 1, "phrase": "...", "japanese": "...", "example_en": "...", "example_ja": "..."}}
  ],
  "dialogue": [
    {{"speaker": "Tutor", "english": "...", "japanese": "..."}},
    {{"speaker": "Masato", "english": "...", "japanese": "..."}}
  ],
  "speech": [
    {{"id": 1, "english": "...", "japanese": "..."}}
  ],
  "translation_practice": [
    {{"id": 1, "japanese": "...", "english": "...", "pause_seconds": 6.0}}
  ]
}}

Volume:
- Aim for a final video around 12 to 15 minutes when possible.
- vocabulary: 14 to 18 items
- dialogue: 10 to 14 lines
- speech: 10 to 14 sentences
- translation_practice: 8 to 12 items
- Prefer slightly more content over overly short output, but keep every item useful for speaking practice.

Transcript:
{transcript}
""".strip()

    body = {
        "model": model,
        "input": [
            {
                "role": "system",
                "content": "You are an expert Japanese-English guide-interpreter coach and curriculum writer. Output valid JSON only.",
            },
            {"role": "user", "content": prompt},
        ],
        "text": {"format": {"type": "json_object"}},
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            payload = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if exc.code == 429 and "insufficient_quota" in detail:
            raise RuntimeError(
                "OpenAI API quota is not available yet. Add payment details or credits in OpenAI Platform Billing, "
                "then retry. This is a billing/quota issue, not a temporary retry issue."
            ) from exc
        raise RuntimeError(f"OpenAI API request failed: HTTP {exc.code}: {detail}") from exc
    return extract_json(response_text(payload))


def snow_country_content() -> dict:
    return {
        "lesson_title": "DMM Lesson Review - Earthquakes, Snow Country, and Winter Safety",
        "target_level": "National Government Licensed Guide Interpreter",
        "learning_goal": {
            "level": "National Government Licensed Guide Interpreter English",
            "focus": "Turn the learner's spoken English into clear, natural, calm explanations suitable for guiding overseas visitors.",
            "correction_style": "Prefer practical corrections: original idea, natural expression, guide-style upgrade, and a short reason.",
        },
        "correction_policy": {
            "include_future_section": True,
            "section_name": "Natural Expression Corrections",
            "purpose": "Use the learner's own spoken English as source material and raise it toward the target guide-interpreter level.",
        },
        "speaker_policy": {
            "default_tutor_label": "Tutor",
            "student_label": "Masato",
            "rule": "Use Tutor and Masato unless the transcript clearly supplies another speaker name.",
        },
        "slide_policy": {
            "opening": "Start with a visible title slide and subtitles; do not begin on a dark or blank screen.",
            "section_breaks": "Insert a section title slide before each of the four parts to create a clear pause.",
        },
        "voice_direction": {
            "teacher_voice_reference": "Use a clear, calm, natural lesson-review voice.",
            "narration_style": "Calm, unhurried, precise pronunciation; short Japanese prompts; natural English at guide-interpreter practice speed.",
        },
        "source_summary": [
            "The lesson discussed earthquake safety, evacuation alerts, and what to do after strong shaking.",
            "It also focused on daily life in snow country, including wet snow, roof snow removal, sliding doors, and winter tourism in Yokote and Akita.",
        ],
        "corrections": [
            {
                "id": 1,
                "original": "My laptop will have a heavier and sudden weight.",
                "natural": "My laptop suddenly became very slow.",
                "guide_level": "My laptop suddenly started lagging, so I had to reboot it before continuing the lesson.",
                "japanese": "パソコンが急に重くなったので、レッスンを続ける前に再起動する必要がありました。",
                "reason": "PCの動作が重い時は heavy より slow, laggy, sluggish が自然です。",
            },
            {
                "id": 2,
                "original": "I want to continue this class way to reboot my laptop.",
                "natural": "I’d like to continue the class after rebooting my laptop.",
                "guide_level": "Could we continue the class after I reboot my laptop?",
                "japanese": "パソコンを再起動した後で、レッスンを続けてもよろしいですか。",
                "reason": "after + 動名詞を使うと、順番が自然に伝わります。",
            },
            {
                "id": 3,
                "original": "Today was a little boring day.",
                "natural": "Today was a little slow.",
                "guide_level": "Today was rather quiet, so I had some time to review English.",
                "japanese": "今日は比較的落ち着いた日だったので、英語を復習する時間がありました。",
                "reason": "boring は否定的に響きやすいので、状況説明では slow や quiet が柔らかいです。",
            },
            {
                "id": 4,
                "original": "The snow is very heavy in winter season.",
                "natural": "There is heavy snowfall in winter.",
                "guide_level": "In winter, this region often receives heavy snowfall, which strongly affects daily life.",
                "japanese": "冬にはこの地域で大雪が降ることが多く、日常生活に大きな影響を与えます。",
                "reason": "雪が多く降ることは heavy snowfall とまとめると自然です。",
            },
            {
                "id": 5,
                "original": "We need to remove snow on the roof.",
                "natural": "We need to remove snow from the roof.",
                "guide_level": "Residents need to remove accumulated snow from their roofs to prevent damage and accidents.",
                "japanese": "住民は被害や事故を防ぐため、屋根に積もった雪を下ろす必要があります。",
                "reason": "屋根から取り除く場合は on ではなく from が自然です。",
            },
            {
                "id": 6,
                "original": "Visitors can know local life from snow.",
                "natural": "Visitors can learn about local life through the snow.",
                "guide_level": "Snow helps visitors understand not only the scenery but also the local way of life.",
                "japanese": "雪は、旅行者が景色だけでなく地域の暮らしを理解する助けになります。",
                "reason": "know より learn about の方が、体験を通じて理解する意味に合います。",
            },
        ],
        "vocabulary": [
            {
                "id": 1,
                "phrase": "evacuation alert",
                "japanese": "避難情報、避難警報",
                "example_en": "When an evacuation alert is issued, residents should move to a safer place quickly.",
                "example_ja": "避難情報が出たら、住民はすみやかに安全な場所へ移動するべきです。",
            },
            {
                "id": 2,
                "phrase": "after the shaking stops",
                "japanese": "揺れが収まった後で",
                "example_en": "After the shaking stops, check your surroundings and avoid broken glass.",
                "example_ja": "揺れが収まった後で、周囲を確認し、割れたガラスを避けてください。",
            },
            {
                "id": 3,
                "phrase": "tsunami warning",
                "japanese": "津波警報",
                "example_en": "A tsunami warning means people near the coast should move to higher ground.",
                "example_ja": "津波警報は、沿岸部の人が高台へ避難すべきことを意味します。",
            },
            {
                "id": 4,
                "phrase": "snow country",
                "japanese": "雪国",
                "example_en": "In snow country, people design houses and daily routines around heavy snowfall.",
                "example_ja": "雪国では、人々は豪雪に合わせて家や日常生活を工夫しています。",
            },
            {
                "id": 5,
                "phrase": "heavy snowfall",
                "japanese": "豪雪、大雪",
                "example_en": "Heavy snowfall can affect transportation, tourism, and daily life.",
                "example_ja": "豪雪は交通、観光、日常生活に影響を与えることがあります。",
            },
            {
                "id": 6,
                "phrase": "wet snow",
                "japanese": "湿った雪",
                "example_en": "Wet snow is heavier than powder snow and can be difficult to remove.",
                "example_ja": "湿った雪は粉雪より重く、除雪が大変なことがあります。",
            },
            {
                "id": 7,
                "phrase": "sliding doors",
                "japanese": "引き戸",
                "example_en": "Sliding doors can be practical in areas where snow piles up outside.",
                "example_ja": "雪が外に積もる地域では、引き戸が実用的な場合があります。",
            },
            {
                "id": 8,
                "phrase": "roof snow removal",
                "japanese": "屋根の雪下ろし",
                "example_en": "Roof snow removal is important because snow can become extremely heavy.",
                "example_ja": "雪は非常に重くなるため、屋根の雪下ろしは重要です。",
            },
            {
                "id": 9,
                "phrase": "winter tourism",
                "japanese": "冬の観光",
                "example_en": "Winter tourism can show visitors both the beauty and difficulty of snowy regions.",
                "example_ja": "冬の観光では、雪国の美しさと大変さの両方を伝えることができます。",
            },
            {
                "id": 10,
                "phrase": "local way of life",
                "japanese": "地域の暮らし",
                "example_en": "A guide should explain the local way of life, not only the scenery.",
                "example_ja": "ガイドは景色だけでなく、地域の暮らしも説明するべきです。",
            },
        ],
        "dialogue": [
            {
                "speaker": "Tutor",
                "english": "How would you explain life in a heavy-snow area to overseas visitors?",
                "japanese": "海外からの旅行者に、豪雪地帯の暮らしをどのように説明しますか。",
            },
            {
                "speaker": "Masato",
                "english": "I would explain that people adapt their homes and routines to the snow, for example by removing snow from roofs.",
                "japanese": "屋根の雪下ろしなど、雪に合わせて家や生活を工夫していると説明します。",
            },
            {
                "speaker": "Tutor",
                "english": "Why is wet snow an important point to mention?",
                "japanese": "湿った雪について説明することはなぜ大切ですか。",
            },
            {
                "speaker": "Masato",
                "english": "Because wet snow is very heavy, so it can create safety risks and make snow removal harder.",
                "japanese": "湿った雪はとても重く、安全上のリスクや除雪の大変さにつながるからです。",
            },
            {
                "speaker": "Tutor",
                "english": "How can you connect this topic to tourism?",
                "japanese": "この話題を観光にどう結びつけられますか。",
            },
            {
                "speaker": "Masato",
                "english": "I can say that winter tourism lets visitors enjoy the beauty of snow while understanding the local way of life.",
                "japanese": "冬の観光では雪の美しさを楽しみながら、地域の暮らしも理解できると説明できます。",
            },
        ],
        "speech": [
            {
                "id": 1,
                "english": "In northern Japan, heavy snowfall is not only a scenic feature but also an important part of daily life.",
                "japanese": "北日本では、豪雪は美しい景色であるだけでなく、日常生活の重要な一部でもあります。",
            },
            {
                "id": 2,
                "english": "People in snow country have developed practical ways to live safely with snow.",
                "japanese": "雪国の人々は、雪と安全に暮らすための実用的な工夫を発展させてきました。",
            },
            {
                "id": 3,
                "english": "For example, roof snow removal is necessary because accumulated snow can become extremely heavy.",
                "japanese": "たとえば、積もった雪は非常に重くなるため、屋根の雪下ろしが必要です。",
            },
            {
                "id": 4,
                "english": "Wet snow is especially difficult to handle because it contains more water and weighs more than dry snow.",
                "japanese": "湿った雪は水分を多く含み、乾いた雪より重いため、特に扱いにくいです。",
            },
            {
                "id": 5,
                "english": "Sliding doors can also be useful because snow outside may block ordinary doors.",
                "japanese": "外に積もった雪が普通のドアをふさぐことがあるため、引き戸も役立ちます。",
            },
            {
                "id": 6,
                "english": "When guiding visitors, it is important to explain both the beauty and the difficulty of winter life.",
                "japanese": "旅行者を案内するときは、冬の暮らしの美しさと大変さの両方を説明することが大切です。",
            },
            {
                "id": 7,
                "english": "This kind of explanation helps visitors understand the culture behind the scenery.",
                "japanese": "このような説明は、旅行者が景色の背景にある文化を理解する助けになります。",
            },
            {
                "id": 8,
                "english": "Earthquake and tsunami safety can also be explained calmly as part of travel guidance.",
                "japanese": "地震や津波への備えも、観光案内の一部として落ち着いて説明できます。",
            },
        ],
        "translation_practice": [
            {
                "id": 1,
                "japanese": "雪国では、豪雪は美しい景色であると同時に、日常生活の大きな課題でもあります。",
                "english": "In snow country, heavy snowfall is both beautiful scenery and a major challenge in daily life.",
                "pause_seconds": 6.0,
            },
            {
                "id": 2,
                "japanese": "湿った雪は重いため、屋根の雪下ろしや除雪が大変になります。",
                "english": "Wet snow is heavy, so roof snow removal and clearing snow become difficult.",
                "pause_seconds": 6.0,
            },
            {
                "id": 3,
                "japanese": "引き戸は、外に雪が積もる地域では実用的な工夫の一つです。",
                "english": "Sliding doors are one practical design in areas where snow piles up outside.",
                "pause_seconds": 6.0,
            },
            {
                "id": 4,
                "japanese": "冬の観光では、雪の美しさだけでなく、地域の暮らしも伝えることが大切です。",
                "english": "In winter tourism, it is important to explain not only the beauty of snow but also the local way of life.",
                "pause_seconds": 7.0,
            },
            {
                "id": 5,
                "japanese": "強い揺れの後は、周囲の安全を確認し、必要なら避難情報に従います。",
                "english": "After strong shaking, check your surroundings and follow evacuation alerts if necessary.",
                "pause_seconds": 7.0,
            },
            {
                "id": 6,
                "japanese": "沿岸部で津波警報が出た場合は、すぐに高台へ避難する必要があります。",
                "english": "If a tsunami warning is issued near the coast, people need to move to higher ground immediately.",
                "pause_seconds": 7.0,
            },
        ],
    }


def generic_content(text: str) -> dict:
    short = text[:500].strip()
    return {
        "lesson_title": "DMM Lesson Review - Today's Lesson",
        "target_level": "National Government Licensed Guide Interpreter",
        "learning_goal": {
            "level": "National Government Licensed Guide Interpreter English",
            "focus": "Turn the learner's spoken English into clear, natural explanations.",
            "correction_style": "Use practical corrections with a natural version and a short reason.",
        },
        "correction_policy": {
            "include_future_section": True,
            "section_name": "Natural Expression Corrections",
            "purpose": "Use the learner's own spoken English as source material and raise it toward the target level.",
        },
        "speaker_policy": {
            "default_tutor_label": "Tutor",
            "student_label": "Masato",
            "rule": "Use Tutor and Masato unless the transcript clearly supplies another speaker name.",
        },
        "slide_policy": {
            "opening": "Start with a visible title slide and subtitles; do not begin on a dark or blank screen.",
            "section_breaks": "Insert a section title slide before each of the four parts to create a clear pause.",
        },
        "voice_direction": {
            "teacher_voice_reference": "Use a clear, calm, natural lesson-review voice.",
            "narration_style": "Calm, unhurried, precise pronunciation; short Japanese prompts; natural English at guide-interpreter practice speed.",
        },
        "source_summary": [
            "This review is based on the newest lesson audio in the folder.",
            short or "The transcript did not contain enough text for a detailed summary.",
        ],
        "corrections": [
            {
                "id": 1,
                "original": "I want to explain it more natural.",
                "natural": "I want to explain it more naturally.",
                "guide_level": "I want to explain it in a clearer and more natural way.",
                "japanese": "それをより明確で自然な形で説明したいです。",
                "reason": "動詞 explain を修飾するので natural ではなく naturally を使います。",
            },
            {
                "id": 2,
                "original": "Please teach me better expression.",
                "natural": "Please teach me a better expression.",
                "guide_level": "Could you help me find a more natural expression?",
                "japanese": "より自然な表現を一緒に考えていただけますか。",
                "reason": "expression は数えられる名詞なので、単数では a が必要です。",
            },
        ],
        "vocabulary": [
            {
                "id": i,
                "phrase": phrase,
                "japanese": japanese,
                "example_en": example,
                "example_ja": example_ja,
            }
            for i, (phrase, japanese, example, example_ja) in enumerate(
                [
                    ("key point", "重要な点", "This is a key point from today's lesson.", "これは今日のレッスンの重要な点です。"),
                    ("explain clearly", "分かりやすく説明する", "A guide should explain clearly and calmly.", "ガイドは分かりやすく落ち着いて説明するべきです。"),
                    ("useful expression", "役立つ表現", "This is a useful expression for speaking practice.", "これはスピーキング練習に役立つ表現です。"),
                    ("daily conversation", "日常会話", "Daily conversation helps build natural fluency.", "日常会話は自然な流暢さを身につける助けになります。"),
                    ("travel guidance", "観光案内", "Travel guidance requires clear and practical English.", "観光案内には明確で実用的な英語が必要です。"),
                    ("safety information", "安全情報", "Safety information should be simple and direct.", "安全情報は簡潔で直接的に伝えるべきです。"),
                ],
                1,
            )
        ],
        "dialogue": [
            {
                "speaker": "Tutor",
                "english": "What was the main topic of today's lesson?",
                "japanese": "今日のレッスンの主な話題は何でしたか。",
            },
            {
                "speaker": "Masato",
                "english": "The lesson gave me useful expressions that I can use for clearer explanations.",
                "japanese": "より分かりやすく説明するために使える表現を学びました。",
            },
            {
                "speaker": "Tutor",
                "english": "How will you practice these expressions?",
                "japanese": "これらの表現をどのように練習しますか。",
            },
            {
                "speaker": "Masato",
                "english": "I will repeat them aloud and use them in short guide-style explanations.",
                "japanese": "声に出して繰り返し、短いガイド風の説明で使って練習します。",
            },
        ],
        "speech": [
            {
                "id": 1,
                "english": "Today's lesson included expressions that are useful for clear communication.",
                "japanese": "今日のレッスンには、明確なコミュニケーションに役立つ表現が含まれていました。",
            },
            {
                "id": 2,
                "english": "I will practice these phrases until I can use them naturally.",
                "japanese": "これらの表現を自然に使えるようになるまで練習します。",
            },
            {
                "id": 3,
                "english": "Short and calm explanations are important in guide-interpreter English.",
                "japanese": "通訳案内士の英語では、短く落ち着いた説明が重要です。",
            },
        ],
        "translation_practice": [
            {
                "id": 1,
                "japanese": "今日のレッスンでは、分かりやすく説明するための表現を学びました。",
                "english": "In today's lesson, I learned expressions for explaining things clearly.",
                "pause_seconds": 6.0,
            },
            {
                "id": 2,
                "japanese": "これらの表現を声に出して練習します。",
                "english": "I will practice these expressions aloud.",
                "pause_seconds": 5.0,
            },
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate review video content from a transcript.")
    parser.add_argument("--transcript", type=Path, default=Path("lesson_transcript_segments.json"))
    parser.add_argument("--output", type=Path, default=Path("review_video_content.json"))
    args = parser.parse_args()

    data = load_transcript(args.transcript)
    text = transcript_text(data)
    load_dotenv()
    if os.environ.get("OPENAI_API_KEY", "").strip():
        print("Using OpenAI API to generate natural review content.")
        content = generate_ai_content(data)
    else:
        print("OPENAI_API_KEY is not set. Using local template content.")
        lowered = text.lower()
        if any(word in lowered for word in ["snow", "snowfall", "yokote", "akita", "roof", "sliding door"]):
            content = snow_country_content()
        else:
            content = generic_content(text)
    content["source_audio"] = data.get("source", "")
    content["source_language"] = data.get("language", "")
    content["source_duration_seconds"] = data.get("duration", 0)
    content.pop("corrections", None)
    args.output.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {args.output} for {content['lesson_title']}")


if __name__ == "__main__":
    main()
