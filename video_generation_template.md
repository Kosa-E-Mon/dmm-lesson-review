# 全国通訳案内士レベル向け 英会話レビュー動画生成テンプレート

## 1. 入力ファイル

- レッスン音声: `2026年6月10日 17_30のレッスン.mp3`
- 参照動画: `2026-06-06_Masato_All_In_One_Lesson_Video.mp4`
- 参照分析: `この動画を徹底的に解説してほしい、分解してほしいんですね。これは英会話コーチと話をした後にレビュー.md`

## 2. 目的

DMM英会話のレッスン音声から、全国通訳案内士試験レベルの学習者向けに、復習・音読・反訳練習まで一つの動画で完結するレビュー教材を作る。

参照動画の特徴は、次の4部構成と、学習者が声に出すための明確な無音ポーズである。

1. Useful Phrases and Vocabulary
2. Natural English Dialogue
3. Speech English Only
4. Translation Practice

## 3. 素材抽出ルール

### 3.1 音声から抽出するもの

レッスン音声を文字起こしし、以下を抜き出す。

- 試験・観光案内で使える重要表現: 12から15個
- 自然な会話に再構成できるトピック: 1テーマ
- スピーチ化できる説明内容: 8から12文
- 反訳練習に適した日本語文: 8から12文

### 3.2 全国通訳案内士レベルへの調整

単なる日常英会話ではなく、以下の観点で表現を整える。

- 日本文化、地理、歴史、観光、マナー説明に転用できる
- 英語は自然だが、試験回答としても品位がある
- 長すぎる文は、ガイド説明で言いやすい長さに分割する
- 難語よりも、正確で使い回しやすい構文を優先する

## 4. 動画全体構成

| Part | 表示名 | 目安量 | 目的 |
| --- | --- | --- | --- |
| 1 | Useful Phrases and Vocabulary | 12から15表現 | 重要表現の入力、発音確認 |
| 2 | Natural English Dialogue | 10から16ターン | 文脈内での表現理解 |
| 3 | Speech English Only | 8から12文 | まとまった説明のリスニング・音読 |
| 4 | Translation Practice | 8から12文 | 日本語から英語への瞬発練習 |

## 5. 画面デザイン仕様

### 共通

- 画面比率: 16:9
- 背景: 白
- アクセント: 深いグリーン
- 本文色: 黒
- 補助テキスト: グレー
- 画面上部左: セクション名と番号
- 中央: メイン英文または日本語
- 下部: 日本語訳、学習ステータス、または指示文

### Part 1: Vocabulary

表示要素:

- 左上: `Vocabulary / Word 01`
- 中央上: 英語表現
- 中央下: 日本語訳
- 最下部: `English -> Japanese -> English -> Example`

英語音声の段階に合わせ、最下部の該当ステップを強調する。

### Part 2: Dialogue

表示要素:

- 左上: `Dialogue / Hiro` または `Dialogue / Masato`
- 中央: 英語セリフ
- 下部: 日本語訳

話者ごとに文字色を変える。

- Hiro: 青
- Masato: 黒

### Part 3: Speech

表示要素:

- 左上: `Speech / Sentence 01`
- 中央: 英文
- 下部: 日本語訳
- 最下部: `English only`

### Part 4: Translation Practice

各文を3段階で表示する。

1. 日本語提示
   - 中央: 日本語のみ
   - 最下部: `Listen to Japanese.`
2. 無音練習
   - 中央: 薄いグレーの日本語
   - 補助: `Silent practice: say it in English.`
3. 英語回答
   - 中央: 英語の正解
   - 下部: 薄いグレーの日本語
   - 最下部: `Check and repeat.`

## 6. ポーズ設計

### Part 1: 1表現あたり約14から15秒

1. 英語表現を読み上げる
2. 無音 1.5秒
3. 日本語訳を読み上げる
4. 無音 1.0秒
5. 英語表現をもう一度読み上げる
6. 無音 1.5秒
7. 例文を読み上げる
8. 無音 3.0から4.0秒
9. 次の表現へ

### Part 2: Dialogue

- 各セリフの後に 1.5から2.0秒
- 返答が自然に聞こえるテンポを優先
- 長いセリフの後は 2.0秒寄りにする

### Part 3: Speech

- 各文の後に 1.2から1.8秒
- 文が長い場合は 2.0秒まで許容
- 日本語訳は表示のみ。音声は英語のみを基本にする

### Part 4: Translation Practice

無音練習の長さは日本語文の難度で変える。

- 短文: 3.5秒
- 中程度: 4.5から5.0秒
- 長文・構文が複雑: 6.0から6.5秒

英語回答の後は、常に 2.0秒の確認・復唱時間を入れる。

## 7. 生成用データ形式

動画生成前に、以下のJSON形式へ変換する。

```json
{
  "lesson_title": "DMM Lesson Review - YYYY-MM-DD",
  "target_level": "National Government Licensed Guide Interpreter",
  "vocabulary": [
    {
      "id": 1,
      "phrase": "be known for",
      "japanese": "で知られている",
      "example_en": "Kyoto is known for its historic temples and traditional streets.",
      "example_ja": "京都は歴史ある寺院と伝統的な街並みで知られています。"
    }
  ],
  "dialogue": [
    {
      "speaker": "Hiro",
      "english": "What would you recommend to visitors who are interested in Japanese history?",
      "japanese": "日本の歴史に興味がある旅行者には何をすすめますか。"
    }
  ],
  "speech": [
    {
      "id": 1,
      "english": "Kyoto offers visitors a chance to experience both history and living tradition.",
      "japanese": "京都では、旅行者が歴史と今も息づく伝統の両方を体験できます。"
    }
  ],
  "translation_practice": [
    {
      "id": 1,
      "japanese": "京都では、歴史と今も息づく伝統の両方を体験できます。",
      "english": "In Kyoto, visitors can experience both history and living tradition.",
      "pause_seconds": 4.5
    }
  ]
}
```

## 8. 音声生成指示

### 声の扱い

元のDMM音声から、先生の声については「低め」「高め」「落ち着いた」「明るい」「男性的に聞こえる」「女性的に聞こえる」などの声質メモは作れる。ただし、本人の性別として断定しない。

完成動画のナレーションは、ユーザー指定を優先する。

- `male`: 男性声
- `female`: 女性声
- `neutral`: 中性的で落ち着いた声
- `match_teacher_perceived_voice`: 先生の声質に近い雰囲気。ただし性別断定ではなく、声の高さ・話速・雰囲気を寄せる

### ナレーション声

- 英語: 落ち着いた自然な速度
- 日本語: 明瞭で短く
- 発音: 観光案内士の口頭試験で使いやすい、聞き取りやすい発音

### 速度

- Vocabulary: ややゆっくり
- Dialogue: 自然な会話速度
- Speech: 聞き取りやすい説明速度
- Translation Practice: 日本語は短く、英語回答は明瞭に

## 9. 動画生成アルゴリズム

1. DMM音声を文字起こしする
2. レッスン内容から重要表現を12から15個選ぶ
3. 各表現に日本語訳と観光案内向け例文を作る
4. レッスン内容をもとに自然な2人会話を作る
5. 会話内容を8から12文のスピーチに変換する
6. スピーチ文を日本語から英語への反訳練習に変換する
7. 各項目にポーズ秒数を割り当てる
8. 画面スライドを生成する
9. 音声とスライドをタイムライン上に配置する
10. 無音時間がテンプレート通り入っているか確認する

## 10. 品質チェック

- Part 1の各語が14から15秒前後に収まっている
- Part 2の話者切り替えが視覚的にわかる
- Part 3は英語だけで通して聞ける
- Part 4の無音時間が文の長さに応じて変化している
- 英文が全国通訳案内士の説明として不自然でない
- 日本語訳が直訳すぎず、理解しやすい
- 画面の文字が長すぎてはみ出していない

## 11. 次に作るべき中間ファイル

本テンプレートの次工程では、以下を作る。

1. `lesson_transcript.md`
2. `review_video_content.json`
3. `review_video_timeline.csv`
4. `generated_review_video.mp4`
