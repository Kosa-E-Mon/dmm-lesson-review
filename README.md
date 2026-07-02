# DMM英会話 レッスンレビュー動画ジェネレーター

オンライン英会話のレッスン録音(MP3)から、復習用の動画とフラッシュカードを自動生成するツール群です。

## パイプライン

```
レッスン録音.mp3
  │ 1. transcribe_lesson.py      … faster-whisperで文字起こし
  ▼
lesson_transcript_segments.json
  │ 2. generate_review_content.py … LLMで復習コンテンツを構成
  ▼                                 (語彙・スピーチ・和文英訳など)
review_video_content.json
  │ 3. build_review_video.py      … スライド画像+TTS音声から動画を生成
  │    (run_generate_review_video.ps1 で一括実行)
  ▼
generated_review_video.mp4
  │ 4. build_flashcard_exports.py … フラッシュカード(CSV/JSON/復習HTML)を生成
  ▼
flashcards.json / flashcard_review.html
```

## 必要なもの

- Python 3.11+
- `.env` に LLM APIキーを設定(`.env.example` を参照)
- ローカルランタイム(初回に配置): faster-whisperモデル(`_models/`)、
  edge-tts、Pillow等の依存(`_pydeps/` ほか)。ffmpegはPATHにあれば自動検出されます。

## フラッシュカードの統合(英語学習ハブ)

`build_flashcard_exports.py` は、[英語学習ハブ](https://github.com/Kosa-E-Mon/english-flashcard-hub)(統合フラッシュカードストア)への
自動同期に対応しています。ハブのフォルダを次のどちらかで指定してください:

- 環境変数 `FLASHCARD_HUB_DIR`
- このフォルダに `hub_location.txt` を作り、ハブのフォルダパスを1行書く

未設定の場合、同期はスキップされます(単体でも動作します)。

## 生成される復習HTML

`flashcard_review.html` は単体で動くSRS(間隔反復)フラッシュカードです。
「ハブ用に書き出す」ボタンで学習履歴ごとJSONに書き出し、英語学習ハブへ取り込めます。
