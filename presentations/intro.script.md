# 進行台本: Claude Codeに、5つの武器を。

> このドキュメントは training-deck が pptx と同時に出力した進行台本です。
> **動画**: そのまま読み上げるセリフ案として / **ライブ**: 講師の話の軸として / **自習教材**: 補足説明として活用できます。

## メタ情報
- コース: Claude Code Skills Pack — 5本の紹介
- セッション番号: 01
- 想定時間: 10 分 (動画なら 5-10 分 / ライブなら 30-60 分が目安)
- ターゲット: 全職種
- editorial サブタイトル: 「Claude Codeを強化する、厳選パックの中身。」

---

## ① 導入フレーズ (現場の風景)

**【画面：表紙 → 導入スライド】**


**講師トーク:**


## ② Before / After (改善イメージ)

**【画面：Before/After スライド】**


**Before (今):**

**After (このセッション後):**


## ③ デモ (見せ場)

**【画面：完成形のデモを 30 秒以内で見せる】**


## ④ 構築手順 (全体像)

**【画面：Blueprint スライド (3 ステップ全体像)】**

**見出し:** 5本のラインナップ、こうなっています。

- **STEP 01 data-analyst** — using Python → docx/xlsxレポート
- **STEP 02 training** — using pptxgenjs → pptx + 台本.md
- **STEP 03 sitemap** — using Next.js → Cmd+K検索
- **STEP 04 liftkit** — using 黄金比 φ → デザイントークン
- **STEP 05 drawio** — using drawio CLI → PNG/SVG/PDF

## ⑤ 設定実演 (3 STEP 詳細)

### STEP 01: data-analyst

**【画面：/data-analyst 実行画面】**

**操作:**

```
1. ヒアリング5問 (誰向け / 目的)
2. 分析計画を提示 → 承認で実行
3. 計算 + AI評価 + Word/Excel生成
```

**講師トーク:**

> 「数式を覚えなくても、用途を答えるだけで分析計画が出ます。RFM・LTV・リテンションまで網羅。」

> ⚠️ **TRAP / 落とし穴:** AI評価は時間がかかる。--no-ai で先確認

### STEP 02: training-deck

**【画面：/training-deck 実行画面】**

**操作:**

```
1. 5問のヒアリング (対象 / 時間)
2. 構成設計 → 6〜17枚のpptx
3. スピーカーノート + 台本.md
```

**講師トーク:**

> 「録画動画でもライブ研修でも同じ data.json で両対応。今のこのデッキも、このSkillで生成しています。」

> ⚠️ **TRAP / 落とし穴:** 字数オーバーは validate_data.js が事前阻止

### STEP 03: sitemap-search

**【画面：/sitemap-search 実行画面】**

**操作:**

```
1. 既存プロジェクトの構成を分析
2. サイトマップページを生成
3. Cmd+K検索 + 困りごと別ナビ
```

**講師トーク:**

> 「ヘッダだけのナビでは迷子が出る。サイトマップ・検索・文脈ナビの3段構えで底上げ。」

> ⚠️ **TRAP / 落とし穴:** fuzzy重みは案件で調整。タイトル3,本文1

### STEP 04: liftkit-design

**【画面：/liftkit-design 実行画面】**

**操作:**

```
1. 既存のTailwind configを読み込み
2. φベースのスケール (3xs〜4xl)
3. font-size/spacing公式を導出
```

**講師トーク:**

> 「padding = fontSize × halfstep / xl のような『理由のあるデザイン』が手に入る。」

> ⚠️ **TRAP / 落とし穴:** 全置換せず、まずタイポから段階移行

### STEP 05: drawio

**【画面：/drawio 実行画面】**

**操作:**

```
1. 自然言語からノード/エッジ構造化
2. .drawio (XML) を生成
3. PNG/SVG/PDFをXML埋め込みで
```

**講師トーク:**

> 「PNGにもXMLが埋め込まれるので、後からdrawioで再編集できる。図のソース管理が楽。」

> ⚠️ **TRAP / 落とし穴:** PNG/SVGも含めて再編集可能なソース扱い

## ⑥ 注意点・活用ポイント

**【画面：CAUTION スライド】**


**【画面：USE SCENES スライド】**

**見出し:** 役職別、最初の1本はこうなる。

**活用シーン:**
- **営業 / マーケ** ─ data-analystでKPIをdocxに
- **講師 / 研修担当** ─ training-deckで台本付きpptx
- **Web開発 / デザイン** ─ sitemap-search + liftkit併用

## ⑦ まとめ・次回予告

**【画面：WRAP UP スライド】**

**見出し:** 5本のラインナップ、これがあなたの武器に。

**持ち帰り:**
1. 5本それぞれが用途を直接支援
2. 役職別の入口で自分の1本を発見
3. 気に入った1本を職場で共有

---

*このドキュメントは training-deck (skills-set) によって自動生成されました。
pptx 側のスピーカーノートにも同じ内容が埋め込まれています。*
