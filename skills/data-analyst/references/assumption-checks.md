# Assumption Checks — 統計診断レイヤー仕様

`common/assumption_checker.py` が各 playbook の冒頭で呼ばれ、独立性 / 正規性 / 等分散性 / 多重共線性 / サンプル数を検査する。違反時は代替手法を推奨。

> なぜこのレイヤーが必要か: 古典的な統計手法（OLS / t検定 / χ² / 線形回帰）は **i.i.d.（独立同分布）と正規性** の前提に依存する。違反したまま結果を読むと、p値・標準誤差・係数が誤った形で報告される。実務での誤判断を避けるため、前提を毎回点検する。

---

## 独立性 (Independence)

`structure_detector.py` が以下4種に分類:

| 構造 | 判定根拠 | 推奨される代替手法 |
|---|---|---|
| **cross_sectional** | 1ユニット1観測。グループ反復なし、時系列なし | 古典手法そのまま |
| **time_series** | 時系列カラムあり、単一系列 | ARIMA / Prophet / 状態空間モデル / VAR |
| **panel** | グループID列で反復観測 + 時系列 | Mixed Effects (statsmodels.MixedLM) / GEE / Fixed Effects |
| **hierarchical** | グループID列で反復観測（時系列なし） | Multilevel / Mixed Effects |

判定ルール:
- `_avg_repeats(col) >= 1.8` を「グループ反復あり」と扱う
- 時系列カラムの存在は date_col の自動検出に依存
- 時系列の **規則性** (`is_regular_time_grid`) もメタデータとして記録

---

## 正規性 (Normality)

A/B testing playbook で連続値 outcome を扱う際に使用。

| サンプルサイズ | 検定 | 帰無仮説 |
|---|---|---|
| 8 ≤ n ≤ 5000 | Shapiro-Wilk | データは正規分布 |
| n > 5000 | Anderson-Darling | データは正規分布 |
| n < 8 | スキップ（True 扱い） | — |

p > 0.05 で正規性 OK と判定。違反時は **Mann-Whitney U test (rank-based)** に切替。

> 留意: t検定は中心極限定理により大標本では正規性違反に頑健。極端なskewやheavy-tailの時のみ注意が必要だが、安全側に倒して鋭敏に検出する設定にしている。

---

## 等分散性 (Homoscedasticity)

A/B testing で2群の分散が等しいかを Levene's test (中央値ベース、非正規でも頑健) で検定。

- p > 0.05 → 等分散 OK → Student's t-test 使用
- p ≤ 0.05 → 違反 → Welch's t-test を強制使用 (sscipy.stats.ttest_ind の equal_var=False)

> Welch's t-test は等分散仮定を置かないため、迷ったら Welch がデフォルトで安全。

---

## 多重共線性 (Multicollinearity)

回帰系 playbook で特徴量間の相関を VIF (Variance Inflation Factor) で検査。

VIF = 1 / (1 - R²ᵢ) — i番目の特徴量を他の特徴量で回帰した時の R²

| VIF | 解釈 |
|---|---|
| 1 | 共線性なし |
| 1〜5 | 軽微 |
| 5〜10 | 注意 |
| > 10 | 重大な共線性 |

VIF > 10 の特徴量があれば違反扱いし、Ridge / Lasso / PCA / 高VIF特徴量除去を推奨。

> 実装は statsmodels が利用可能ならそちらを使い、なければ scikit-learn の LinearRegression で R² を計算する手動実装にフォールバック。

---

## サンプルサイズの妥当性

各分析タイプに最低基準を設定（実務的な目安）:

| 分析 | 最低 n | 単位 |
|---|---|---|
| eda | 1 | 行 |
| cro | 1 | — |
| content | 20 | テキスト件数 |
| funnel / rfm | 30 | ユーザー |
| ab | 30 | **群あたり** |
| ltv / retention / regression | 50 | ユーザー |
| recommender | 50 | ユーザー × アイテム |
| attribution | 100 | パス |
| growth | 100 | ユーザー |

下回る場合は警告のみ出して実行を継続。Bayesian / Bootstrap / 信頼区間ベースの推定を推奨。

---

## 残差診断 (回帰playbookのみ)

線形回帰の妥当性は、予測精度だけでなく残差 (実測 - 予測) の振る舞いで判断する:

| 検定 | 検査内容 | 違反時の対処 |
|---|---|---|
| **Durbin-Watson** | 残差の自己相関 | 1.5 < DW < 2.5 が許容範囲。違反時は時系列モデルへ |
| **Breusch-Pagan** | 不均一分散 | p > 0.05 で均一分散 OK。違反時は WLS / HC3 ロバスト標準誤差 |
| **Shapiro-Wilk on residuals** | 残差正規性 | p > 0.05 で正規性 OK。違反時は log変換 / GLM |
| **Cook's distance** | 影響観測 | d > 4/n を要注意観測としてカウント |

---

## Cox PH 比例ハザード仮定 (retention playbookのみ)

生存分析の Cox PH モデルは「**ハザード比が時間に対して一定**」という強い仮定に依存する。違反すると係数の解釈が誤りになる。

`lifelines.statistics.proportional_hazard_test` で Schoenfeld 残差検定を実施:

- p > 0.05 → 比例ハザード仮定 OK
- p ≤ 0.05 → 違反 → AFT (Accelerated Failure Time) モデル / 時変係数 Cox を推奨

---

## レポートでの提示方法

各 playbook の出力 (AnalysisResult) には:

1. `summary.highlights` の中に `⚠️ 前提検証警告: ...` 行を追加
2. `tables` に「前提検証レポート」を1テーブル追加
3. `summary.recommendations` に違反項目別の代替手法を `priority="high"` で追加
4. `metadata["assumptions"]` に AssumptionReport.to_dict() を保存

これにより Excel / Word / HTML / PDF のどのフォーマットでも、ユーザーは仮定違反と推奨対応を確認できる。
