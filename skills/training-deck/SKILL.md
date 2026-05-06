---
name: training-deck
description: "研修 1 セッション分 (動画 10 分 / ライブ 30-60 分想定) のスライドデッキ pptx を、テーマからヒアリング → 構成設計 → 進行台本 → pptx 生成までワンコマンドで作成する。13 枚版 / 編集マガジン風 (白背景 × 単色赤アクセント) / 文字重なり・はみ出し対策込み / 録画動画とライブ研修の両方に対応。研修スライド、研修資料、研修動画、ライブ研修、ウェビナー、AI研修 pptx、編集マガジン風 pptx の時に使用。"
user-invocable: true
argument-hint: "[テーマ] [--duration=10] [--target=営業] [--tools=ChatGPT,Slack] [--output=path]"
---

# Training Deck — 研修スライド生成スキル

研修 1 セッション分の **13 枚 pptx** を、テーマからワンコマンドで生成するスキル。
編集マガジン風デザイン (白背景 × 単色赤アクセント `#E54B30` × Hiragino Sans × 細罫線) を採用。

## 形式は問わない (動画 / ライブ 両対応)

このスキルは以下のいずれにも使えます:

- **録画動画** (1 本 5-10 分の研修動画コンテンツ) — 講師が読み上げる「セリフ」を台本に書く
- **ライブ研修 / ウェビナー** (30-60 分の同期型セッション) — 講師が話す「トーク」のキーフレーズを書く
- **集合研修** (対面ワークショップ) — 同上、進行ペースは現場で調整
- **自習教材** (受講者が自分で読む) — 「セリフ」「トーク」を補足説明として書く

→ data.json の `talk` フィールドは「**動画ならセリフ全文 / ライブならキーフレーズ**」の両方に使える設計。スライド側の見え方は変わりません。

## このスキルを使う時

- AI 活用研修 / 業務効率化研修などの1 セッション分のスライドを作りたい
- テーマだけ決まっていて、構成・台本骨子・スライドを一気通貫で作りたい
- 編集マガジン風のクリーンな見た目で、文字重なり / はみ出しを起こしたくない

## このスキルを使わない時

- 複数ツールの並列比較スライド → `tool-comparison-deck` を使う
- 商談・提案用の高品質 pptx → `proposal-deck` を使う
- データ分析レポート → `data-analyst` を使う

---

## 全体フロー (6 フェーズ)

```
[Phase 0]  起動 — 引数 + テーマをパース
[Phase 1]  ヒアリング — 不足項目を最大4件まとめて1回で質問
[Phase 2]  構成設計 — 6 要素テンプレで研修セッションの骨格を組む
                       (references/design-guide-6elements.md)
[Phase 3]  台本骨子 — 7 セクション (導入 / Before-After / デモ /
                       構築手順 / 設定実演 / 注意点 / まとめ)
                       (references/session-script-format.md)
[Phase 4]  data.json 構築 — templates/data_template.json の構造で組み立て
[Phase 5]  pptx 生成 — node scripts/training_deck_generator.js data.json
                       (前段で必ず validate_data.js で字数・はみ出し検証)
                       同時に <output>.script.md (進行台本) も出力
                       全 13 スライドにスピーカーノートを自動埋め込み
[Phase 6]  完成報告 — 出力パス (pptx + script.md) + スライド要約
```

---

## 引数

| 引数 | 必須 | デフォルト | 説明 |
|---|---|---|---|
| `<theme>` | ✓ | — | テーマ (例: 「議事録AIで会議メモを社内共有」) |
| `--duration` |  | `10` | セッション想定時間 (分。動画なら 5-10 / ライブなら 30-60 が目安) |
| `--target` |  | (auto) | ターゲット職種 (例: `営業`, `事務,マーケ`) |
| `--goal` |  | (auto) | 完成ゴール (例: `自動共有まで`) |
| `--tools` |  | (auto) | 使用ツール (例: `ChatGPT,Slack`) |
| `--video-no` |  | `01` | セッション番号 (videoNo フィールドにマップ) |
| `--output` |  | `./output/training_deck.pptx` | 出力ファイルパス |

---

## ヒアリング (Phase 1)

引数で渡されなかった項目だけを **1 回で最大 4 件** まとめて `AskUserQuestion` で確認:

| 必須項目 | 例 |
|---|---|
| セッションタイトル | 「議事録AIで会議メモを自動共有」 |
| 形式 | 録画動画 / ライブ / 自習 |
| ターゲット職種 | 営業 / CS / 事務 / マーケ … |
| 完成ゴール | 「実装後に自動投稿まで」 |
| 使用ツール | ChatGPT / Slack / Notion 等 |

任意項目: セッション時間 (動画 5-10 分 / ライブ 30-60 分が目安)、現場あるあるエピソード。

---

## 同時に生成される 2 ファイル

`training_deck_generator.js` を実行すると、`outputPath` で指定した pptx に加えて、
**同じパス** に `.script.md` も自動生成される (例: `output.pptx` → `output.script.md`)。

| ファイル | 内容 | 用途 |
|---|---|---|
| `<output>.pptx` | 13 枚スライド + **全スライドにスピーカーノート埋め込み済** | プレゼン本体。PowerPoint のノート表示で講師トークも確認できる |
| `<output>.script.md` | **7 セクション構成の進行台本** (Markdown) | 動画収録のセリフ / ライブ研修の進行台本 / 自習教材の補足説明 として使える |

スピーカーノートには各スライドに対応する「画面 + 操作 + 講師トーク + 落とし穴」が入る。
進行台本 (`.script.md`) は writeup スタイルの完全な台本で、別途読み合わせ・印刷に向く。

両者の内容は同期しており、ユーザーが `D.notes.<slideKey>` を上書き指定すれば
そちらが優先される (詳細は `references/data_schema.md` 参照)。

---

## pptx 生成のアプローチ

このスキルは **2 つの方法** で pptx を生成できる:

### A. ローカルジェネレータを使う (デフォルト・即生成)
```bash
node scripts/training_deck_generator.js data.json
```
- pptxgenjs ベースで 13 スライドを生成
- 文字幅自動調整・字数オーバー検出・はみ出し対策込み

### B. document-skills:pptx を呼ぶ (高度な調整が必要な場合)
- Claude が `document-skills:pptx` を Skill ツール経由で起動
- このスキルが組み立てた `data.json` を渡し、document-skills:pptx に「13 枚の編集マガジン風 pptx を作る」よう指示
- 細かなレイアウト調整・写真埋め込み・追加スライドが容易

**Claude へのガイダンス**:
- 即座に pptx が必要 → A (ローカルジェネレータ)
- 写真や複雑な視覚要素を組み込みたい → B (document-skills:pptx)

どちらの場合も **本スキルの `references/design_principles.md` と `references/slide_anatomy.md` の規約を必ず守る** こと。

---

## 文字重なり・はみ出し対策 (絶対 NG)

このスキルでは **文字の重なり・はみ出しを致命的エラーとして扱う**:

1. **`scripts/validate_data.js` を pptx 生成の前に必ず実行** する
   - 見出しの字数オーバー → ERROR (生成中止)
   - 配列長違反 → ERROR
   - 禁止表現混入 → ERROR

2. **`training_deck_generator.js` 内部のフォントサイズ自動調整**
   - 字数 → 推定テキスト幅 → 必要に応じて段階的にフォントサイズを下げる
   - はみ出しそうな場合は自動切り詰め (… 付加)

3. **生成後の目視検証手順** (動作確認に必須):
   ```bash
   soffice --headless --convert-to pdf --outdir /tmp output.pptx
   pdftoppm -jpeg -r 100 /tmp/output.pdf /tmp/preview
   # 13 枚すべてを目視 → 文字の重なり / はみ出し / 切れがないか確認
   ```

詳細は `references/design_principles.md` の「字数制限と自動調整」を参照。

---

## 構成設計の原則 (Phase 2 — 6 要素)

`references/design-guide-6elements.md` を必ず参照。要点:

1. **想定する現場課題** — 誰が・どの場面で・何に困っているか (数値で具体化)
2. **理想の状態 (Before/After)** — 改善率は **20-30% を目安**
3. **作る仕組みの目的** — 1 文で完成形を表現
4. **実装イメージ** — 画面・操作・結果を言語化
5. **実際の作り方** — **3 ステップ厳守** (4 つ以上は不可)
6. **活用シーン** — 2-3 パターン以上、職種をまたいだ汎用例

**禁止表現** (validate_data.js が検出してエラーにする):
- 「革命的」「完全自動化」「95% 削減」「100%」「誰でも簡単に」

---

## 台本骨子の原則 (Phase 3 — 7 セクション)

`references/session-script-format.md` を必ず参照。要点:

1. **導入フレーズ** — 現場の「あるある」から共感
2. **Before/After** — 具体的な作業手順と時間
3. **デモ (見せ場)** — 完成形を先に見せる
4. **構築手順 (全体像)** — 3 ステップ以内で全体像
5. **設定実演** — 「画面 / 操作 / トーク」3 点セット (動画ならセリフ、ライブならトーク要点)
6. **注意点・活用ポイント** — NG 事例 + OK 対策
7. **まとめ・次回予告** — 持ち帰りリスト + 橋渡し

**台本のトーク** は口語 (「〜です」「〜ですね」) で書く。
- **動画**: そのまま読み上げるセリフとして 1 分あたり 250-300 文字を目安
- **ライブ**: 講師の話の「軸」となるキーフレーズだけを書く (30-60% の文字量で OK)

---

## スライド構成 (内容に応じて 6-17 枚で可変)

枚数は固定ではなく、**渡したデータに応じて自動で伸縮** する。COVER と WRAP UP 以外は省略可能で、ステップ数 (BLUEPRINT / STEP DETAIL) も 2-5 に対応。

| # | セクション | 出現条件 | 内容 |
|---|---|---|---|
| — | COVER | **必須** | タイトル + 編集サブタイトル + 対象職種 |
| — | OPENING | `openingHeadline` or `openingStory` あり | 現場の風景 (引用 + 本文 + ASCII モック) |
| — | BACK OF ENVELOPE | `backOfEnvelope` あり | 数値の試算 (factor1 × factor2 = total) |
| — | BEFORE / AFTER | `beforeAfter` あり | 左 Before / 右 After 2 列 + 改善率 |
| — | GOAL | `judgments` あり | 持ち帰る判断軸 (2-3) |
| — | DEMO | `demo` あり | 完成形 (スクショ or ASCII モック) + 注目 3 点 |
| — | BLUEPRINT | `blueprint.steps` あり | **2-5 ステップ全体像** (USING / OUTCOME) |
| — | STEP DETAIL × N | `stepDetails` の長さぶん | 各ステップ詳細 (画面 / 操作 / トーク / TRAP) |
| — | CAUTION | `cautionNg` or `cautionOks` あり | NG / OK の 2 列 |
| — | USE SCENES | `useScenes` あり | 活用シーン 2-3 カード |
| — | WRAP UP | **必須** | 持ち帰り 3 つ + 次回予告 |

### 想定ボリューム

| 用途 | スライド数の目安 |
|---|---|
| 5 分動画 (シンプル業務) | 6-9 枚 (COVER / OPENING / BLUEPRINT / STEP×2-3 / WRAP) |
| 10 分動画 (標準) | 13 枚 (全セクション + 3 ステップ) |
| 30 分ライブ研修 (中規模) | 14-17 枚 (全セクション + 4-5 ステップ) |
| 60 分ライブ研修 (深掘り) | 18-22 枚 (全セクション + 6-8 ステップ) |

ステップ数を 6 つ以上にしたい場合は `stepDetails` を 6-8 件入れる (ただし BLUEPRINT スライドは最大 5 ステップまで表示)。

### 明示的な順序指定

`D.outline` 配列で順序とセクションの選択を上書き可能:

```jsonc
{
  "outline": ["cover", "opening", "blueprint", "step:0", "step:1", "wrap"]
}
```

利用可能トークン: `cover`, `opening`, `boe`, `ba`, `goal`, `demo`, `blueprint`, `step:N` (N は 0-indexed), `caution`, `useScenes`, `wrap`

---

## 必要な環境

```bash
# Node.js + 必要パッケージ (グローバル)
npm install -g pptxgenjs react react-dom react-icons sharp

# プレビュー (任意・推奨)
brew install --cask libreoffice  # soffice
brew install poppler             # pdftoppm
```

---

## 動作確認手順

```bash
# 1. サンプル data.json で生成テスト
cd ~/.claude/skills/training-deck
node scripts/training_deck_generator.js examples/example_minutes_to_slack.json

# 2. 検証 (字数・はみ出し・禁止表現)
node scripts/validate_data.js examples/example_minutes_to_slack.json

# 3. PDF プレビュー (任意)
soffice --headless --convert-to pdf --outdir /tmp /tmp/training_deck_minutes.pptx
pdftoppm -jpeg -r 100 /tmp/training_deck_minutes.pdf /tmp/preview
ls /tmp/preview-*.jpg  # 13 枚あるはず
```

---

## 参照ドキュメント

| ファイル | 内容 |
|---|---|
| `references/data_schema.md` | data.json 全フィールドの詳細仕様 |
| `references/design_principles.md` | 配色・フォント・字数制限・自動調整・禁止事項 |
| `references/slide_anatomy.md` | 13 スライドそれぞれの目的・字数制限・良い例 / NG 例 |
| `references/session-script-format.md` | 7 セクション台本フォーマット |
| `references/design-guide-6elements.md` | 6 要素テンプレ (構成設計) |
| `references/prerequisite-courses.md` | 前提コースカタログ |
