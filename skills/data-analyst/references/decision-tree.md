# Decision Tree — データ → 分析手法の振り分けルール

このドキュメントは Claude が `--type auto` で呼ばれた時に、`scripts/examine.py` の結果と組み合わせて分析手法を選定する際の判断基準を定義する。

> **重要**: 全ての分析タイプは実行前に `common/assumption_checker.py` を呼び、独立性 / 正規性 / 等分散性 / 多重共線性 / サンプル数を診断する。違反検出時は代替手法（Mann-Whitney / Mixed Effects / GLM 等）に自動切替し、ユーザーに警告を提示する。

## Step 0: データ構造の判定（最優先）

`common/structure_detector.py` がデータの **構造的型** を以下4種に分類する:

| 構造 | 判定条件 | 推奨分析方針 |
|---|---|---|
| **cross_sectional** | 1ユニット1観測（独立） | 古典的統計手法をそのまま使える |
| **time_series** | 時系列カラムあり、単一系列 | ARIMA / Prophet / 状態空間モデル |
| **panel** | グループ列で反復観測 + 時系列 | Mixed Effects / GEE / Fixed Effects |
| **hierarchical** | グループ列で反復観測（時系列なし） | Multilevel / Mixed Effects |

→ **panel / time_series / hierarchical** に該当する場合、通常の i.i.d. 仮定を置く分析（OLS回帰、t検定、χ²検定など）は **標準誤差が誤推定** されるため、警告と代替手法の提案を必ず出す。

---

## Step 1: データ検査結果から特徴を抽出

`examine.py` は以下を返す:

```json
{
  "n_rows": 12345,
  "n_cols": 12,
  "columns": [
    {"name": "user_id", "dtype": "int64", "n_unique": 1234, "null_pct": 0.0, "role": "id"},
    {"name": "purchase_date", "dtype": "datetime64", "n_unique": 365, "null_pct": 0.0, "role": "date"},
    {"name": "amount", "dtype": "float64", "n_unique": 5678, "null_pct": 0.0, "role": "numeric"},
    ...
  ],
  "detected_keys": {
    "user_id_col": "user_id",
    "date_col": "purchase_date",
    "amount_col": "amount",
    "item_id_col": null,
    "variant_col": null,
    "channel_col": null,
    "step_col": null,
    "text_col": null,
    "target_col": null
  },
  "suggestions": ["rfm", "ltv", "retention"]
}
```

`role` の自動推定ルール:
- `id` — int/string で n_unique > 0.5 * n_rows
- `date` — datetime 型 or 名前に `date|time|created|at|timestamp` を含む
- `numeric` — float/int で role=id ではない
- `category` — n_unique < 50 の string/object
- `text` — string で平均長 > 30 文字
- `binary` — n_unique == 2

`detected_keys` の推定ルール:
- `user_id_col` ← role=id かつ名前が `user|customer|account|member|uid|cust` を含む
- `item_id_col` ← role=id かつ名前が `item|product|sku|content|article` を含む
- `date_col` ← role=date のうち最も多くの行で値があるカラム
- `amount_col` ← role=numeric かつ名前が `amount|price|revenue|sales|value|spend|gmv` を含む
- `variant_col` ← role=category かつ名前が `variant|treatment|group|arm|test_group` を含む
- `channel_col` ← role=category かつ名前が `channel|source|medium|campaign|utm` を含む
- `step_col` ← role=category かつ名前が `step|stage|funnel|action|event_name` を含む
- `text_col` ← role=text のうち最大平均長のカラム
- `target_col` ← 引数 `--target` で明示指定 / または最後の数値カラム

---

## Step 2: 分析タイプの選定ルール

検出された keys の組み合わせを以下のルールで照合（**上から順に評価、複数マッチ可**）。

### Rule 1: 顧客取引データ
**条件**: `user_id_col` AND `date_col` AND `amount_col`

**選択**: `rfm` + `ltv` + `retention`

**理由**: 「誰が・いつ・いくら」が揃えば顧客行動の代表3分析が成立する。

---

### Rule 2: A/Bテストデータ
**条件**: `variant_col` AND (数値 outcome OR binary outcome)

**選択**: `ab`

**理由**: 群分けがあれば統計検定で効果差を測れる。

---

### Rule 3: アトリビューション/マーケミックスデータ
**条件**: `channel_col` AND (CV列 OR conversion フラグ)

**選択**: `attribution`

**理由**: チャネル別貢献度の算出（マルコフ/Shapley/ヒューリスティック）。

---

### Rule 4: ファネル/コンバージョンデータ
**条件**: `step_col` AND `user_id_col`（または step順序が明示）

**選択**: `funnel`

**理由**: 各ステップの転換率とボトルネックを特定。

---

### Rule 5: レコメンド向きデータ
**条件**: `user_id_col` AND `item_id_col`

**選択**: `recommender`

**理由**: ユーザー×アイテムの行列があれば協調フィルタリングが組める。

---

### Rule 6: 回帰モデリング向き
**条件**: `target_col`（数値・連続）AND 特徴量カラムが2本以上 AND `user_id_col` 不在 OR target が user_id 系でない

**選択**: `regression`

**理由**: 数値ターゲットの予測。ID系がメインだとRFM系が優先される。

---

### Rule 7: コンテンツ/NLP分析
**条件**: `text_col` あり AND テキスト行が n_rows の50%以上で存在

**選択**: `content`

**理由**: テキスト主体なら感情分析・トピック抽出を提案。

---

### Rule 8: ユーザー行動セグメンテーション
**条件**: `user_id_col` AND 数値 behavior カラム複数（visits, sessions, events 等）AND amount_col 不在

**選択**: `profile`

**理由**: 金額情報なしでも行動パターンでクラスタリング可能。

---

### Rule 9: グロース/Uplift分析
**条件**: `variant_col` AND `user_id_col` AND treatment effect を測りたい場合

**選択**: `growth`

**理由**: 単純なA/Bを超えてユーザー別Upliftを推定する場合。デフォルトは `ab` を推奨し、ユーザーから「Uplift分析」と明示された時のみ `growth`。

---

### Rule 10: CRO戦略レイヤー
**条件**: ユーザーが「CRO」「コンバージョン改善」「説得要素監査」と言及

**選択**: `cro`

**理由**: 計算ではなくフレームワーク。`funnel` と組み合わせて戦略提言を行う。

---

### Rule 11 (デフォルト): EDA
**条件**: 上記いずれにもマッチしない / データの中身が不明

**選択**: `eda`

**理由**: まず探索的に見て、データ品質と分布を把握してから再振り分け。

---

## Step 3: 推奨セットの組み立て

複数ルールにマッチした場合は **互いに補完するセット**として提案する:

| 検出されたシナリオ | 推奨セット |
|---|---|
| 顧客取引データ | `rfm + ltv + retention`（誰が・いくらの顧客で、将来いくら使うか、いつ離脱するか） |
| ECサイト購買 + クリック | `rfm + funnel + recommender` |
| マーケキャンペーン | `attribution + ab + growth` |
| サブスクサービス | `retention + ltv + profile` |
| コンテンツメディア | `content + funnel + retention` |
| 不明・初見 | `eda` 単独。EDA結果を見てから再提案。 |

---

## Step 4: ユーザーへの提示テンプレ

```
データを検査しました:
- 行数: 12,345
- 主要カラム: user_id, purchase_date, amount, channel
- 検出シナリオ: 顧客取引データ + マルチチャネル

以下の分析を提案します:
  1. RFM顧客セグメンテーション（VIP抽出）
  2. LTV予測（次の12ヶ月の予測売上）
  3. アトリビューション分析（チャネル貢献度）
  4. リテンション分析（チャーンリスク）

このまま実行してよろしいですか？
（一部だけ実行したい場合は「RFMだけ」「LTVは不要」のように指示してください）
```
