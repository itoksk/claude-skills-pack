# data.json Schema — training-deck

13 スライド版の data.json 全フィールド仕様。

## 動的アウトライン (内容に応じてスライド数が伸縮)

スライド数は固定ではなく、`data.json` の中身に応じて自動的に決まる。

### 自動判定ルール

| セクション | 含まれる条件 |
|---|---|
| COVER | 常に含まれる |
| OPENING | `openingHeadline` or `openingStory` あり |
| BACK OF ENVELOPE | `backOfEnvelope` オブジェクトあり |
| BEFORE / AFTER | `beforeAfter` オブジェクトあり |
| GOAL | `judgments` 配列あり (1+ 件) |
| DEMO | `demo` オブジェクトあり (headline or points) |
| BLUEPRINT | `blueprint.steps` 配列あり (2+ 件) |
| STEP DETAIL × N | `stepDetails` 配列の長さぶん展開 |
| CAUTION | `cautionNg` or `cautionOks` あり |
| USE SCENES | `useScenes` 配列あり (1+ 件) |
| WRAP UP | 常に含まれる |

### `outline` で順序とセクションを上書き

明示的に指定したい場合は `D.outline` 配列で:

```jsonc
{
  "outline": ["cover", "opening", "blueprint", "step:0", "step:1", "wrap"]
}
```

利用可能トークン:
- `cover` / `opening` / `boe` / `ba` / `goal` / `demo`
- `blueprint` / `step:N` (N は stepDetails の 0-indexed インデックス)
- `caution` / `useScenes` / `wrap`

`outline` を指定すると、データ存在チェックは無視されてその順序通りに出力される。

### ステップ数の柔軟性

- `blueprint.steps`: **2-5 件** (BLUEPRINT スライドの 1 行カードレイアウト)
- `stepDetails`: **2-8 件** (各 1 枚の詳細スライド)
- 不一致の場合は警告だけ出る (BLUEPRINT は先頭 5 件まで表示、STEP DETAIL は配列分すべて展開)

---

## 自動生成される副産物

`training_deck_generator.js` を実行すると、pptx 本体に加えて **同時に 2 つの副産物** が作られる:

1. **スピーカーノート** — 13 スライドすべてに、対応するセクションの内容 (画面 / 操作 / トーク / 落とし穴) が自動で埋め込まれる。PowerPoint のノート表示で見える。
2. **`<outputPath>.script.md`** — Markdown 形式の進行台本。7 セクション構成 (writeup スタイル)。動画収録のセリフ / ライブ進行台本 / 自習教材の補足説明として再利用できる。

### `notes` フィールド (任意・上書き用)

自動生成されるノートを上書きしたい場合、`D.notes` オブジェクトで指定できる:

```jsonc
{
  "notes": {
    "cover":     "表紙でのトーク内容を上書き",
    "opening":   "01 OPENING のトークを上書き",
    "boe":       "02 BACK OF ENVELOPE のトークを上書き",
    "ba":        "03 BEFORE/AFTER のトークを上書き",
    "goal":      "04 GOAL のトークを上書き",
    "demo":      "05 DEMO のトークを上書き",
    "blueprint": "06 BLUEPRINT のトークを上書き",
    "step1":     "07 STEP 01 のトークを上書き",
    "step2":     "08 STEP 02 のトークを上書き",
    "step3":     "09 STEP 03 のトークを上書き",
    "caution":   "10 CAUTION のトークを上書き",
    "useScenes": "11 USE SCENES のトークを上書き",
    "wrap":      "12 WRAP UP のトークを上書き"
  }
}
```

通常は省略でOK。`stepDetails[i].talk` と `openingStory` から自動で組み立てられる。
個別に長いトークを書きたい時だけ `notes.<key>` を使う。

---

## トップレベル (必須 / 推奨)

| フィールド | 型 | 必須 | 用途 / 字数 |
|---|---|---|---|
| `course` | string | ✓ | コース名 (例: `AI活用研修 - 業務効率化編`) |
| `videoNo` | string | ✓ | セッション番号 (例: `03`) |
| `videoTitle` | string | ✓ | セッションタイトル (30 字以内) |
| `duration` | number | 推奨 | セッション時間 (分、デフォルト 10) |
| `target` | string | 推奨 | ターゲット職種 (例: `営業/CS`) |
| `outputPath` | string | ✓ | 出力 .pptx の絶対 or 相対パス |

## Slide 01 — COVER

| フィールド | 型 | 用途 |
|---|---|---|
| `coverEditorial` | string | editorial サブタイトル (30 字以内、例: `会議メモは、書く時代から流す時代へ。`) |

`videoTitle` を中央に表示。`、`/`。`/`！` で 2 行に自動分割。

## Slide 02 — OPENING (現場の風景)

| フィールド | 型 | 用途 |
|---|---|---|
| `openingHeadline` | string | 30 字以内の問いかけ (例: `毎週、議事録に1時間かけていませんか？`) |
| `openingStory` | string[] | 引用 + 本文 (各行 60 字以内) — 1 行目は『 』で引用扱い |
| `sceneTime` | string | 右下のシーン時刻 (例: `17:30`) |

## Slide 03 — BACK OF ENVELOPE (試算)

```jsonc
{
  "backOfEnvelopeHeadline": "手書き議事録の、試算。",
  "backOfEnvelope": {
    "factor1": { "label": "PER MEETING", "value": "40", "unit": "分" },
    "factor2": { "label": "WEEKLY",      "value": "3",  "unit": "回" },
    "total":   { "label": "MONTHLY",     "value": "8",  "unit": "時間",
                  "suffix": "の作業" },
    "commentMain": [
      { "text": "本来やりたい仕事の時間が、" },
      { "text": "この作業", "bold": true },
      { "text": "に消えている。" }
    ],
    "commentSub": "1ヶ月単位で見ると、無視できない量。"
  }
}
```

`factor1 × factor2 = total` の式表現。値の桁数で文字サイズ自動調整 (1-2 桁=92, 3 桁=72, 4 桁=56)。`total.suffix` は赤字で強調。

## Slide 04 — BEFORE / AFTER

```jsonc
{
  "beforeAfter": {
    "headline": "40分の手作業を、12分の確認に。",
    "before": ["録音を聞き直す", "要点を箇条書きに", "Slackに貼り付け"],
    "after":  ["録音をAIに渡す", "出力を確認", "Slack自動投稿"],
    "improvement": { "from": 40, "to": 12, "unit": "分" }
  }
}
```

- `before` / `after` は 2-4 件 (1 件は短く 20 字以内目安)
- `improvement.from`/`to` から削減率は自動計算 (`(1 - to/from) * 100`)
- 50% 超は validate_data.js で警告

## Slide 05 — GOAL (判断軸)

```jsonc
{
  "goalHeadline": "今日のゴールは、判断軸を3つ持ち帰ること。",
  "judgments": [
    { "label": "どこから自動化するか", "tool": "Whisper", "reason": "音声→テキストが先" },
    { "label": "誰がレビューするか",   "tool": "ChatGPT", "reason": "要点抽出を任せる" },
    { "label": "どう共有するか",       "tool": "Slack",   "reason": "既存導線に乗せる" }
  ]
}
```

3 件固定。`label` は質問形式、`tool` は答え (key concept)、`reason` は 1 行説明。

## Slide 06 — DEMO

```jsonc
{
  "demo": {
    "headline": "完成形：録音→3分でSlack投稿。",
    "screenshotPath": "",
    "points": [
      { "shortLabel": "POINT 01", "title": "音声録音", "body": "ボイレコで普通に録音" },
      { "shortLabel": "POINT 02", "title": "AI処理",   "body": "1クリックで要点抽出" },
      { "shortLabel": "POINT 03", "title": "投稿",     "body": "チャンネルへ自動共有" }
    ]
  }
}
```

- `screenshotPath`: 相対パス (data.json から相対)。空 or 不在なら ASCII mockup。
- `points`: 2-3 件。

## Slide 07 — BLUEPRINT (3 ステップ全体像)

```jsonc
{
  "blueprint": {
    "headline": "3ステップで完成。",
    "steps": [
      { "no": "01", "title": "音声→テキスト", "tool": "Whisper", "outcome": "文字起こしファイル" },
      { "no": "02", "title": "要点抽出",      "tool": "ChatGPT", "outcome": "Markdown議事録" },
      { "no": "03", "title": "Slack投稿",     "tool": "Webhook", "outcome": "チャンネル投稿" }
    ]
  }
}
```

**必ず 3 ステップ**。`title`/`tool`/`outcome` を埋める。

## Slide 08-10 — STEP DETAIL (3 ステップ詳細)

```jsonc
{
  "stepDetails": [
    {
      "title": "音声→テキスト",
      "screenLabel": "Whisper API設定画面",
      "inputHint": "API キーを貼り付け",
      "operation": "1. OpenAI 管理画面でAPIキーを発行\n2. 録音ファイル (mp3/wav) をアップ\n3. curl で送信して結果を取得",
      "talk": "「ここでAPIキーを貼り付けます。一度きりの作業なので、最初だけ丁寧に。」",
      "highlights": ["一度きりの作業"],
      "trap": "音声ファイルは25MB制限。長い会議は分割が必要"
    },
    /* step 02, 03 */
  ]
}
```

**必ず 3 件**。各 step は:
- `title`: ステップタイトル
- `screenLabel`: スライド上部に出る画面名 (例: `Whisper API 設定画面`)
- `inputHint`: モック入力欄のプレースホルダー
- `operation`: 操作手順 (改行で複数行可)
- `talk`: 講師トーク (口語、引用符『 』で囲うのは省略可)
- `highlights`: トーク内の黄背景ハイライト対象 (string[])
- `trap`: 落とし穴 (1 行、赤フチボックスで表示)

## Slide 11 — CAUTION (NG / OK)

```jsonc
{
  "cautionHeadline": "やってはいけない、を先に覚える。",
  "cautionNg": "録音内容を全社オープンチャンネルにそのまま流す",
  "cautionNgEmphasis": ["全社オープンチャンネル", "そのまま"],
  "cautionOks": [
    "投稿前に内容を必ず人間が確認する",
    "個人情報・取引先名はマスクする",
    "クローズドチャンネルから始める"
  ]
}
```

- `cautionNg` 内の `cautionNgEmphasis` 配列にあるテキストは赤下線で強調
- `cautionOks` は 2-4 件

## Slide 12 — USE SCENES

```jsonc
{
  "useScenesHeadline": "他の場面でも、同じ仕組みで効く。",
  "useScenes": [
    { "label": "週次定例",     "body": "顧客名は伏せて要点だけ共有" },
    { "label": "1on1ふり返り",  "body": "メモ係いらず、本人の頭は会話に集中" },
    { "label": "ウェビナー後", "body": "登壇内容→FAQ生成までワンセット" }
  ]
}
```

`useScenes` は 2-3 件。

## Slide 13 — WRAP UP

```jsonc
{
  "wrapHeadline": "明日の朝イチで、最初の1本を試す。",
  "wrapTakeaways": [
    "Whisper でまず文字起こし",
    "ChatGPT に要点を書かせる",
    "Slack Webhook で投稿"
  ],
  "nextEp": {
    "num": "04",
    "title": "議事録から営業アクションを自動生成",
    "hook": "次回は、AIが翌週のToDoまで提案します。"
  }
}
```

- `wrapTakeaways`: 2-3 件。明日朝イチで実行できる粒度に。
- `nextEp` は任意 (なければ「END OF VIDEO」表示)

## バリデーションルール

| ルール | 出力 |
|---|---|
| 必須フィールド (outputPath / videoTitle / course) 欠落 | エラー終了 |
| 各見出し 30 字超 | 警告 |
| openingStory 各行 60 字超 | 警告 |
| blueprint.steps が 3 件でない | 警告 |
| stepDetails が 3 件でない | 警告 |
| beforeAfter.improvement の改善率 50% 超 | 警告 |
| 禁止表現 (革命的 / 完全自動化 / 95% 削減 / 100% / 誰でも簡単に) | 警告 |

詳細は `scripts/validate_data.js` を参照。
