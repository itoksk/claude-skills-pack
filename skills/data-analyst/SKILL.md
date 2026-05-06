---
name: data-analyst
description: "汎用データ分析スキル。CSV/Excel/JSON/Parquet/TXT を渡すと、ヒアリング → 分析計画 → 実行 → AI による総合所見 → document-skills で polish された Word/Excel/PowerPoint/PDF レポート の流れで成果物を作る。RFM / LTV / リテンション / A/B / アトリビューション / ファネル / 回帰 / レコメンド / NLP / Uplift / プロファイリング / EDA / CRO 戦略 を自動振り分け。データ分析、統計分析、機械学習予測、レポート生成、資料作成、データレポート、分析計画の時に使用。"
user-invocable: true
argument-hint: "[input-file] [--type=auto|rfm|ltv|...] [--format=json|xlsx|docx|pptx|html|pdf]"
---

# Data Analyst — 統合データ分析スキル

データを渡すと **ヒアリング → 分析計画 → 実行 → AI評価 → document-skills で polish された成果物** の流れで対応するスキル。データ分析の知識がない依頼者にも理解しやすいレポートを作る。

## 重要な設計原則

このスキルは「**計算は Python (再現性) / 設計は Claude + document-skills (品質)**」の役割分担で動く:

- **Python スクリプト**: 決定的な分析計算 → JSON で出力
- **Claude**: ヒアリング・計画立案・JSON を読んだ AI 総合評価
- **document-skills**: docx / xlsx / pptx / pdf の polish された最終成果物

**Python のレガシー reporter (xlsx/docx/html/pdf) も残してあるが、Claude 経由で呼ばれた時は必ず JSON を出力 → document-skills で再生成する。**

---

## このスキルを使用する時

- CSV / Excel / JSON / Parquet / TXT のデータを渡されて「分析して」「レポート作って」と言われた時
- 「経営会議用の資料を作って」「マーケ会議のスライドを」と言われた時
- 「A/Bテストの結果を統計検定して」「LTV を予測して」など特定手法を指定された時
- 「どんな分析が向いてるかな？」と相談された時

## このスキルを使用しない時

- 単発の SQL クエリ実行
- 機械学習モデルの本番デプロイ
- リアルタイムダッシュボード構築 (Looker / Metabase 等のBIツール領域)
- データ収集・スクレイピング

---

## 3つの動作モード

### 1. 計画モード (デフォルト・最推奨)

**起動条件**: フラグなしで `/data-analyst data.csv` のように呼ばれた時。

**フロー**:

```
[Step 1] データ検査
    $ python scripts/examine.py <input>
    → JSON で {columns, dtypes, structure, suggestions} を取得

[Step 2] ヒアリング (5問)
    references/intake-questions.md の質問を提示。
    ユーザーの回答を集める。短く・選択肢ベースで負担を減らす。

[Step 3] 分析計画の立案
    references/goal-to-analysis.md を参照して、
    ユーザーの目的・読み手・期限に合った分析タイプを絞り込む。

    出力: 「○○のために、△△と□□の分析を行います。
            ▽▽向けの〔形式〕で出します。」

[Step 4] ユーザー確認
    「この計画で進めてよろしいですか？」と1回だけ確認。
    変更要望があれば反映。

[Step 5] 分析実行
    $ python scripts/analyze.py --type <types> --input <file> \\
          --format json --output ./output/result.json
    → 分析結果を JSON で生成

[Step 6] AI による総合所見の生成
    references/ai-synthesis-template.md に従って Claude が JSON を読み、
    ユーザーの目的・読み手に合わせた自然言語の総合評価を書く。
    複数分析の横断的な発見をピックアップ。

[Step 7] document-skills で最終成果物を生成
    references/output-routing.md に従って、
    読み手・目的に合った document-skills を選んで polish された成果物を作成。
    AI 評価セクションも含める。

[Step 8] 完成報告
    生成ファイルパスと、要点 (3行以内) を伝える。
```

### 2. クイックモード

**起動条件**: `--type rfm,ltv` のように分析タイプが明示された時。

ヒアリングをスキップして即実行。出力は JSON + 指定された format。document-skills は使わない (シンプル・高速)。

### 3. 自動モード

**起動条件**: `--type auto` で起動。

`references/decision-tree.md` のルールでデータ構造から分析タイプを自動選定し、ヒアリングなしで即実行。

---

## ドキュメント生成の指針 (重要)

**Claude 経由でレポートを作る時は必ず document-skills を使う**。Python スクリプトの xlsx/docx/html reporter は CI 自動化のためのフォールバック用。

`references/output-routing.md` に詳細なルーティングルールあり。基本方針:

| 読み手 / 目的 | 推奨フォーマット | 使用する skill |
|---|---|---|
| 経営層・取締役 | docx (4-6ページ) + pptx | `document-skills:docx`, `document-skills:pptx` |
| マーケ・営業マネージャー | docx (主) + xlsx (詳細データ) | `document-skills:docx`, `document-skills:xlsx` |
| データチーム | xlsx (主) + json | `document-skills:xlsx` (Python の xlsx reporter でも可) |
| 共有・公開用 | pdf | `document-skills:pdf` (docx → pdf 変換) |
| プレゼン (会議発表) | pptx (10-15枚) | `document-skills:pptx` |
| インタラクティブ (Web) | HTML | Python の html reporter (Plotly対応) |

document-skills を呼ぶ時、Claude は **JSON ファイルパスと AI 評価テキストを渡す**。document-skills 側がレイアウト・タイポグラフィ・色を整える。

---

## AI 評価の指針

`references/ai-synthesis-template.md` に詳細あり。要点:

各分析の機械的な出力を、Claude が **ユーザー文脈に合わせて自然言語で再合成**する。例:

```
🤖 AIによる総合所見

【1. 離脱の本丸は『3ヶ月目』にある】
コホート分析を見ると、獲得後 90 日でリテンションが 50% 切る。
1ヶ月目 (78%) と 3ヶ月目 (47%) のギャップが特に大きい。

【2. 離脱予兆は『最終購入から60日』】
RFM の AT_RISK セグメント 25人 のうち、23人が「最終購入から 60-90 日」層。

【3. 来週の経営会議への提案】
- 短期: 60日経過ユーザーへのリエンゲージメール (即実行可)
- 中期: 3ヶ月目の体験設計を見直す
- 指標: 30/60/90日リテンションを週次トラッキング
```

→ ヒアリングで集めた「読み手・目的・期限・既知事実」を踏まえた読み方をする。

---

## 引数

| 引数 | 必須 | デフォルト | 説明 |
|---|---|---|---|
| `<input-file>` | ✓ | - | 分析対象データ。CSV / Excel (.xlsx) / JSON / JSONL / Parquet / TSV / TXT。複数可。 |
| `--type` |  | (計画モード) | 分析タイプ。`auto` / `rfm` / `ltv` / `retention` / `funnel` / `ab` / `attribution` / `recommender` / `regression` / `content` / `growth` / `profile` / `cro` / `eda`。指定で計画モードをスキップ。 |
| `--format` |  | `json` | 出力形式。`json` (推奨・Claude経由) / `xlsx` / `docx` / `html` / `pdf`。カンマ区切り可。 |
| `--output` |  | `./output/result.json` | 出力ファイルパス。 |
| `--sheet` |  | (auto) | xlsx の対象シート名。 |
| `--target` |  | (auto) | 回帰の目的変数カラム名。 |
| `--churn-days` |  | `30` | チャーン定義の非アクティブ日数。 |
| `--funnel-order` |  | (auto) | ファネルのステップ順序をカンマ区切り。 |
| `--funnel-mode` |  | `auto` | `strict` / `relaxed` / `auto`。 |
| `--step-col` |  | (auto) | ファネルの step カラム名。 |
| `--clusters` |  | (auto) | rfm/profile のクラスタ数。 |

## 関連スクリプト

- `scripts/examine.py [file] [--sheet] [--list-sheets]` — データ検査のみ
- `scripts/integrate.py [files] --base [src] --join [src on=col]` — 複数テーブル統合 (xlsx シート / 複数 CSV を join)

---

## 統計診断レイヤー

全 13 playbook が `common/assumption_checker.py` を呼び出し:

| 検査項目 | 手法 | 違反時の対処 |
|---|---|---|
| 独立性 | structure_detector | Mixed Effects / 時系列モデルを推奨 |
| 正規性 | Shapiro-Wilk / Anderson-Darling | Mann-Whitney U に切替 |
| 等分散性 | Levene's test | Welch's t-test 強制 |
| 多重共線性 | VIF | Ridge / 特徴量除去を推奨 |
| サンプル数 | 手法別最低基準 | Bayesian / Bootstrap を提案 |

回帰系では追加で残差診断 (Durbin-Watson / Breusch-Pagan / Shapiro / Cook's distance)、Cox PH では Schoenfeld 残差で比例ハザード仮定を検定。

---

## やさしい解説 + 用語集

各 AnalysisResult には `plain_explanation` (何をしたか / 何が分かったか / どうすれば良いか / 注意点) と `glossary` (50+ 用語のやさしい日本語定義) が埋め込まれる。

document-skills でレポートを作る時は、これらを必ず取り込む (経営層・非エンジニア向けに重要)。

---

## 日本語データ対応

- カラム名の日本語キーワード (顧客 / 商品 / 取引日 / 金額 / チャネル) で自動検出
- matplotlib の日本語フォント自動設定 (Hiragino / Noto / Yu Gothic)
- content_nlp は **fugashi (UniDic)** で形態素解析 (`pip install fugashi unidic-lite`)

---

## 参照ドキュメント

| ファイル | 用途 |
|---|---|
| `references/decision-tree.md` | データ→分析手法の自動振り分けルール |
| `references/intake-questions.md` | **計画モードのヒアリング標準項目** |
| `references/goal-to-analysis.md` | **目的→推奨分析タイプのマッピング** |
| `references/output-routing.md` | **読み手→出力フォーマット/document-skills のマッピング** |
| `references/ai-synthesis-template.md` | **AI 評価セクションの書き方ガイド** |
| `references/output-schema.md` | playbooks ↔ reporters の標準スキーマ |
| `references/assumption-checks.md` | 統計診断レイヤーの仕様 |
| `references/cro-framework.md` | CRO 戦略フレームワーク |
| `references/library-catalog.md` | 必要パッケージ一覧 |
