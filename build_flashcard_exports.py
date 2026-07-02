from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path


CONTENT_PATH = Path("review_video_content.json")
CSV_OUT = Path("flashcards.csv")
JSON_OUT = Path("flashcards.json")
HTML_OUT = Path("flashcard_review.html")
HUB_LOCATION_FILE = Path(__file__).resolve().parent / "hub_location.txt"


def hub_importer_path() -> Path | None:
    """英語学習ハブの場所を環境変数 FLASHCARD_HUB_DIR または hub_location.txt から解決する。"""
    hub_dir = os.environ.get("FLASHCARD_HUB_DIR", "").strip()
    if not hub_dir and HUB_LOCATION_FILE.exists():
        hub_dir = HUB_LOCATION_FILE.read_text(encoding="utf-8-sig").strip()
    if not hub_dir:
        return None
    return Path(hub_dir) / "import_cards.py"


def make_cards(content: dict) -> list[dict]:
    lesson = content.get("lesson_title", "DMM Lesson Review")
    source_key = card_source_key(content)
    cards: list[dict] = []

    for item in content.get("vocabulary", []):
        cards.append(
            {
                "deck": lesson,
                "card_type": "vocabulary",
                "id": f"{source_key}-vocab-{item['id']:02d}",
                "front_en": item["phrase"],
                "back_ja": item["japanese"],
                "example_en": item.get("example_en", ""),
                "example_ja": item.get("example_ja", ""),
                "source_part": "Useful Phrases and Vocabulary",
                "ease": 2.5,
                "interval_days": 0,
                "due_date": date.today().isoformat(),
                "study_count": 0,
                "correct_count": 0,
                "last_studied": "",
            }
        )

    for item in content.get("speech", []):
        cards.append(
            {
                "deck": lesson,
                "card_type": "sentence_en_to_ja",
                "id": f"{source_key}-speech-{item['id']:02d}",
                "front_en": item["english"],
                "back_ja": item["japanese"],
                "example_en": "",
                "example_ja": "",
                "source_part": "Speech English Only",
                "ease": 2.5,
                "interval_days": 0,
                "due_date": date.today().isoformat(),
                "study_count": 0,
                "correct_count": 0,
                "last_studied": "",
            }
        )

    for item in content.get("translation_practice", []):
        cards.append(
            {
                "deck": lesson,
                "card_type": "translation_ja_to_en",
                "id": f"{source_key}-translation-{item['id']:02d}",
                "front_en": item["english"],
                "back_ja": item["japanese"],
                "example_en": item["english"],
                "example_ja": item["japanese"],
                "source_part": "Translation Practice",
                "ease": 2.5,
                "interval_days": 0,
                "due_date": date.today().isoformat(),
                "study_count": 0,
                "correct_count": 0,
                "last_studied": "",
            }
        )

    return cards


def card_source_key(content: dict) -> str:
    raw = str(content.get("source_audio") or content.get("lesson_title") or "lesson")
    raw = Path(raw).stem
    asciiish = re.sub(r"[^0-9A-Za-z]+", "-", raw).strip("-").lower()
    if asciiish:
        return asciiish[:48]
    return "lesson-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def read_existing_cards() -> list[dict]:
    if not JSON_OUT.exists():
        return []
    try:
        data = json.loads(JSON_OUT.read_text(encoding="utf-8"))
    except Exception:
        return []
    cards = data.get("cards", data if isinstance(data, list) else [])
    return cards if isinstance(cards, list) else []


def merge_cards(existing: list[dict], new_cards: list[dict]) -> list[dict]:
    study_fields = {"ease", "interval_days", "due_date", "study_count", "correct_count", "last_studied"}
    merged: dict[str, dict] = {}
    semantic_keys: dict[str, str] = {}
    order: list[str] = []

    for card in existing:
        key = card.get("id") or f"{card.get('deck','')}|{card.get('card_type','')}|{card.get('front_en','')}|{card.get('back_ja','')}"
        if key not in merged:
            order.append(key)
        merged[key] = dict(card)
        semantic_keys[card_semantic_key(card)] = key

    for card in new_cards:
        semantic_key = card_semantic_key(card)
        key = semantic_keys.get(semantic_key) or card.get("id") or semantic_key
        if key in merged:
            preserved = {field: merged[key].get(field) for field in study_fields if field in merged[key]}
            updated = dict(card)
            updated.update(preserved)
            merged[key] = updated
        else:
            order.append(key)
            merged[key] = dict(card)
            semantic_keys[semantic_key] = key

    return [merged[key] for key in order]


def card_semantic_key(card: dict) -> str:
    return "|".join(
        str(card.get(field, "")).strip().casefold()
        for field in ("deck", "card_type", "front_en", "back_ja")
    )


def write_csv(cards: list[dict]) -> None:
    fieldnames: list[str] = []
    for card in cards:
        for key in card:
            if key not in fieldnames:
                fieldnames.append(key)
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(cards)


def write_json(cards: list[dict]) -> None:
    JSON_OUT.write_text(json.dumps({"cards": cards}, ensure_ascii=False, indent=2), encoding="utf-8")


def html_doc(cards: list[dict]) -> str:
    data = json.dumps(cards, ensure_ascii=False)
    escaped_data = data.replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>DMM Lesson Flashcards</title>
  <style>
    :root {{
      --green: #007056;
      --blue: #286687;
      --purple: #664c91;
      --ink: #202424;
      --muted: #6b7174;
      --line: #d8d9d4;
      --bg: #f6f7f3;
      --panel: #fffefa;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Meiryo", "Yu Gothic", system-ui, sans-serif;
    }}
    header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 18px 24px;
      border-top: 10px solid var(--green);
      border-bottom: 1px solid var(--line);
      background: #fff;
    }}
    h1 {{
      margin: 0;
      font-size: 22px;
      font-weight: 700;
      color: var(--green);
    }}
    main {{
      width: min(1060px, calc(100vw - 28px));
      margin: 24px auto;
      display: grid;
      grid-template-columns: 280px 1fr;
      gap: 18px;
    }}
    aside, .card, .stats {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
    }}
    aside {{ padding: 16px; align-self: start; }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 0;
      margin-bottom: 14px;
      overflow: hidden;
    }}
    .stat {{
      padding: 12px 14px;
      border-right: 1px solid var(--line);
    }}
    .stat:last-child {{ border-right: 0; }}
    .stat b {{ display: block; font-size: 22px; }}
    .stat span {{ color: var(--muted); font-size: 12px; }}
    label {{ display: block; margin: 12px 0 6px; color: var(--muted); font-size: 13px; }}
    select, button {{
      width: 100%;
      min-height: 40px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--ink);
      font: inherit;
    }}
    button {{
      cursor: pointer;
      border-color: transparent;
      background: var(--green);
      color: #fff;
      font-weight: 700;
    }}
    button.secondary {{ background: #eef2f0; color: var(--green); border-color: #d5ded9; }}
    button.warn {{ background: #7f5b2d; }}
    .check-row {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin: 12px 0;
      color: var(--muted);
      font-size: 13px;
    }}
    .check-row input {{ width: 16px; height: 16px; }}
    .card {{
      min-height: 430px;
      padding: 28px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }}
    .meta {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      color: var(--muted);
      font-size: 14px;
    }}
    .prompt {{
      margin: 42px 0 28px;
      font-size: 38px;
      line-height: 1.45;
      text-align: center;
    }}
    .answer {{
      display: none;
      border-top: 1px solid var(--line);
      padding-top: 22px;
      color: var(--muted);
      font-size: 22px;
      line-height: 1.65;
    }}
    .answer.show {{ display: block; }}
    .example {{
      margin-top: 16px;
      padding: 14px;
      background: #f2f5f4;
      border-radius: 6px;
      color: var(--ink);
      font-size: 16px;
    }}
    .actions {{
      display: grid;
      grid-template-columns: 1fr 1fr 1fr;
      gap: 10px;
      margin-top: 16px;
    }}
    .audio-row {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .review-line {{
      margin-top: 12px;
      color: var(--muted);
      font-size: 13px;
      text-align: right;
    }}
    @media (max-width: 820px) {{
      main {{ grid-template-columns: 1fr; }}
      .stats {{ grid-template-columns: repeat(2, 1fr); }}
      .prompt {{ font-size: 28px; }}
      header {{ align-items: flex-start; flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>DMM Lesson Flashcards</h1>
    <div id="deckName"></div>
  </header>
  <main>
    <aside>
      <div class="stats">
        <div class="stat"><b id="dueCount">0</b><span>Due</span></div>
        <div class="stat"><b id="doneCount">0</b><span>Studied</span></div>
        <div class="stat"><b id="knownRate">0%</b><span>Accuracy</span></div>
        <div class="stat"><b id="totalCount">0</b><span>Total</span></div>
      </div>
      <label for="mode">Mode</label>
      <select id="mode">
        <option value="due">Due cards</option>
        <option value="all">All cards</option>
        <option value="vocabulary">Vocabulary</option>
        <option value="translation_ja_to_en">Translation practice</option>
        <option value="sentence_en_to_ja">Speech sentences</option>
      </select>
      <label for="direction">Direction</label>
      <select id="direction">
        <option value="auto">Auto</option>
        <option value="en-ja">English -> Japanese</option>
        <option value="ja-en">Japanese -> English</option>
      </select>
      <div style="height:12px"></div>
      <label class="check-row"><input id="autoSpeak" type="checkbox"> Auto play English</label>
      <button id="nextBtn">Next Card</button>
      <div style="height:10px"></div>
      <button class="secondary" id="exportBtn">ハブ用に書き出す</button>
      <div style="height:10px"></div>
      <button class="secondary" id="resetBtn">Reset Progress</button>
    </aside>
    <section>
      <div class="card">
        <div>
          <div class="meta">
            <span id="part"></span>
            <span id="progress"></span>
          </div>
          <div class="prompt" id="prompt"></div>
          <div class="answer" id="answer"></div>
        </div>
        <div>
          <div class="audio-row">
            <button class="secondary" id="speakBtn">Play English</button>
            <button id="showBtn">Show Answer</button>
          </div>
          <div class="actions">
            <button class="warn" data-grade="again">Again</button>
            <button class="secondary" data-grade="hard">Hard</button>
            <button data-grade="good">Good</button>
          </div>
          <div class="review-line" id="reviewLine"></div>
        </div>
      </div>
    </section>
  </main>
  <script>
    const seedCards = {escaped_data};
    const storageKey = "dmm-review-flashcards-v1";
    const today = () => new Date().toISOString().slice(0, 10);
    const addDays = (days) => {{
      const d = new Date();
      d.setDate(d.getDate() + days);
      return d.toISOString().slice(0, 10);
    }};
    let state = JSON.parse(localStorage.getItem(storageKey) || "null") || {{
      cards: seedCards.map(c => ({{ ...c }})),
      cursor: 0,
      autoSpeak: false
    }};
    const save = () => localStorage.setItem(storageKey, JSON.stringify(state));
    function mergeSeedCards() {{
      const byId = new Map(state.cards.map(c => [c.id, c]));
      for (const seed of seedCards) {{
        if (!byId.has(seed.id)) {{
          state.cards.push({{ ...seed }});
          continue;
        }}
        const old = byId.get(seed.id);
        const progress = {{
          ease: old.ease,
          interval_days: old.interval_days,
          due_date: old.due_date,
          study_count: old.study_count,
          correct_count: old.correct_count,
          last_studied: old.last_studied
        }};
        Object.assign(old, seed, progress);
      }}
      save();
    }}
    mergeSeedCards();
    const el = id => document.getElementById(id);
    let current = null;
    let currentDirection = "en-ja";

    function filteredCards() {{
      const mode = el("mode").value;
      const now = today();
      let cards = state.cards;
      if (mode === "due") cards = cards.filter(c => !c.due_date || c.due_date <= now);
      if (mode !== "due" && mode !== "all") cards = cards.filter(c => c.card_type === mode);
      return cards;
    }}

    function chooseCard() {{
      const cards = filteredCards();
      if (!cards.length) return null;
      cards.sort((a, b) => (a.due_date || "").localeCompare(b.due_date || "") || a.study_count - b.study_count);
      return cards[0];
    }}

    function directionFor(card) {{
      const selected = el("direction").value;
      if (selected !== "auto") return selected;
      return card.card_type === "translation_ja_to_en" ? "ja-en" : "en-ja";
    }}

    function renderStats() {{
      const now = today();
      const due = state.cards.filter(c => !c.due_date || c.due_date <= now).length;
      const studied = state.cards.reduce((sum, c) => sum + Number(c.study_count || 0), 0);
      const correct = state.cards.reduce((sum, c) => sum + Number(c.correct_count || 0), 0);
      el("dueCount").textContent = due;
      el("doneCount").textContent = studied;
      el("knownRate").textContent = studied ? Math.round(correct / studied * 100) + "%" : "0%";
      el("totalCount").textContent = state.cards.length;
      el("deckName").textContent = state.cards[0]?.deck || "";
    }}

    function renderCard() {{
      current = chooseCard();
      renderStats();
      el("answer").classList.remove("show");
      if (!current) {{
        el("part").textContent = "Done";
        el("progress").textContent = "";
        el("prompt").textContent = "今日の復習カードは終わりです。";
        el("answer").innerHTML = "";
        el("reviewLine").textContent = "";
        return;
      }}
      currentDirection = directionFor(current);
      el("part").textContent = current.source_part;
      el("progress").textContent = `${{current.study_count || 0}} reviews`;
      el("prompt").textContent = currentDirection === "ja-en" ? current.back_ja : current.front_en;
      const mainAnswer = currentDirection === "ja-en" ? current.front_en : current.back_ja;
      const ex = current.example_en
        ? `<div class="example">${{formatMultiline(current.example_en)}}<br>${{formatMultiline(current.example_ja || "")}}</div>`
        : "";
      el("answer").innerHTML = `${{escapeHtml(mainAnswer)}}${{ex}}`;
      el("reviewLine").textContent = `Next due: ${{current.due_date || today()}}`;
      if (state.autoSpeak) window.setTimeout(() => speakEnglish(), 250);
    }}

    function englishTextForAudio() {{
      if (!current) return "";
      return current.audio_en || current.front_en || current.example_en || "";
    }}

    function chooseEnglishVoice() {{
      const voices = window.speechSynthesis ? speechSynthesis.getVoices() : [];
      return voices.find(v => /^en[-_]/i.test(v.lang) && /natural|aria|jenny|guy|zira|samantha|google|microsoft/i.test(v.name))
        || voices.find(v => /^en[-_]/i.test(v.lang))
        || null;
    }}

    function speakEnglish() {{
      const text = englishTextForAudio();
      if (!text || !window.speechSynthesis) return;
      speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "en-US";
      utterance.rate = 0.86;
      utterance.pitch = 1.02;
      utterance.volume = 1;
      const voice = chooseEnglishVoice();
      if (voice) utterance.voice = voice;
      speechSynthesis.speak(utterance);
    }}

    function escapeHtml(value) {{
      return String(value).replace(/[&<>"']/g, ch => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[ch]));
    }}

    function formatMultiline(value) {{
      return escapeHtml(value).replace(/\\n/g, "<br>");
    }}

    function gradeCurrent(grade) {{
      if (!current) return;
      current.study_count = Number(current.study_count || 0) + 1;
      current.last_studied = today();
      let interval = Number(current.interval_days || 0);
      let ease = Number(current.ease || 2.5);
      if (grade === "again") {{
        interval = 0;
        ease = Math.max(1.3, ease - 0.2);
        current.due_date = today();
      }} else if (grade === "hard") {{
        interval = Math.max(1, Math.ceil(interval * 1.4) || 1);
        ease = Math.max(1.3, ease - 0.05);
        current.due_date = addDays(interval);
      }} else {{
        current.correct_count = Number(current.correct_count || 0) + 1;
        interval = interval === 0 ? 1 : Math.ceil(interval * ease);
        ease = Math.min(3.2, ease + 0.08);
        current.due_date = addDays(interval);
      }}
      current.interval_days = interval;
      current.ease = Math.round(ease * 100) / 100;
      save();
      renderCard();
    }}

    el("showBtn").addEventListener("click", () => el("answer").classList.add("show"));
    el("speakBtn").addEventListener("click", speakEnglish);
    el("nextBtn").addEventListener("click", renderCard);
    document.querySelectorAll("[data-grade]").forEach(btn => btn.addEventListener("click", () => gradeCurrent(btn.dataset.grade)));
    el("mode").addEventListener("change", renderCard);
    el("direction").addEventListener("change", renderCard);
    el("autoSpeak").checked = !!state.autoSpeak;
    el("autoSpeak").addEventListener("change", () => {{
      state.autoSpeak = el("autoSpeak").checked;
      save();
      if (state.autoSpeak) speakEnglish();
    }});
    if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {{}};
    el("exportBtn").addEventListener("click", () => {{
      const blob = new Blob([JSON.stringify({{ cards: state.cards }}, null, 2)], {{ type: "application/json;charset=utf-8" }});
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "dmm-flashcards-progress.json";
      link.click();
      URL.revokeObjectURL(link.href);
    }});
    el("resetBtn").addEventListener("click", () => {{
      if (!confirm("学習履歴をリセットしますか？")) return;
      localStorage.removeItem(storageKey);
      state = {{ cards: seedCards.map(c => ({{ ...c }})), cursor: 0, autoSpeak: false }};
      renderCard();
    }});
    renderCard();
  </script>
</body>
</html>
"""


def write_html(cards: list[dict]) -> None:
    HTML_OUT.write_text(html_doc(cards), encoding="utf-8")


def sync_to_hub() -> None:
    """英語学習ハブの中央ストア(flashcards.json)へカードを同期する。"""
    importer = hub_importer_path()
    if importer is None:
        print("hub sync skipped: FLASHCARD_HUB_DIR も hub_location.txt も未設定")
        return
    if not importer.exists():
        print(f"hub sync skipped: {importer} not found")
        return
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(importer), str(JSON_OUT.resolve())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode == 0:
        print(result.stdout.strip())
    else:
        print(f"hub sync failed: {result.stderr.strip()}")


def main() -> None:
    content = json.loads(CONTENT_PATH.read_text(encoding="utf-8"))
    existing = [card for card in read_existing_cards() if card.get("card_type") != "correction_natural"]
    cards = merge_cards(existing, make_cards(content))
    write_csv(cards)
    write_json(cards)
    write_html(cards)
    sync_to_hub()


if __name__ == "__main__":
    main()
