# Library Catalog — `requirements.txt` の中身解説

各ライブラリがどの playbook / reporter で使われているか、なぜ必要かをまとめた参照表。

---

## コア

| ライブラリ | バージョン | 用途 | 使う playbook |
|---|---|---|---|
| `pandas` | ≥2.0 | DataFrame の基本操作 | 全playbook |
| `numpy` | ≥1.24 | 数値計算 | 全playbook |
| `scipy` | ≥1.11 | 統計検定 (t検定 / χ²検定 / 正規分布) | ab, attribution |

---

## 統計 / ML

| ライブラリ | 用途 | 使う playbook |
|---|---|---|
| `scikit-learn` | K-means, Linear/RandomForest 回帰, ロジスティック回帰, TF-IDF, train_test_split, metrics | rfm, ltv, retention, regression, growth_uplift, user_profiling, content_nlp, recommender |
| `statsmodels` | 主に予約 (時系列・GLM の高度な需要時) | (未使用、将来追加用) |
| `lifelines` | Kaplan-Meier 生存推定、Cox 比例ハザード | retention |
| `xgboost` | 勾配ブースティング (将来 retention/regression での候補) | (オプション) |

---

## レコメンド

| ライブラリ | 用途 | 使う playbook |
|---|---|---|
| `scikit-surprise` | （オプション）SVD、KNN、評価メトリクス | recommender (現実装は numpy ベースで動作するので必須ではない) |

---

## NLP

| ライブラリ | 用途 | 使う playbook |
|---|---|---|
| `vaderSentiment` | 英語ベースの感情分析（日本語にもラフに動作） | content_nlp |
| `nltk` | （オプション）追加のストップワード・形態素解析 | content_nlp（フォールバック未使用） |

→ 日本語の精緻な感情分析が必要なら `oseti`、形態素解析が必要なら `ginza` / `mecab-python3` への差し替えを検討。

---

## ネットワーク分析

| ライブラリ | 用途 | 使う playbook |
|---|---|---|
| `networkx` | チャネル遷移グラフの構築・レイアウト | attribution |

---

## 可視化

| ライブラリ | 用途 | 使う |
|---|---|---|
| `matplotlib` | xlsx/docx/pdf 用のチャート画像生成 | chart_renderer (xlsx, word, pdf reporters) |
| `seaborn` | matplotlib スタイリング（オプション） | (現状未使用) |
| `plotly` | HTML レポートの対話型チャート | (CDN経由のため Python 側では未import) |

---

## I/O

| ライブラリ | 用途 |
|---|---|
| `openpyxl` | Excel (.xlsx) 出力 |
| `xlsxwriter` | （オプション）高速xlsx代替 |
| `python-docx` | Word (.docx) 出力 |
| `pyarrow` | Parquet 入力 |

---

## オプショナル（PDF出力）

PDF出力には外部ツールが必要（reporter は自動検出）:
- **WeasyPrint**: `pip install weasyprint` （推奨）
- **Chrome / Chromium**: `--headless` モードでフォールバック
- どちらも無い場合は HTML を出力し、ユーザーに PDF 化を案内

---

## インストール

```bash
pip install -r ~/.claude/skills/data-analyst/requirements.txt

# PDF を使う場合
pip install weasyprint
```

依存関係が重い場合は段階的インストールも可:

```bash
# 最小（EDA + RFM + LTV + 基本回帰のみ）
pip install pandas numpy scipy scikit-learn matplotlib openpyxl python-docx

# + リテンション
pip install lifelines

# + NLP
pip install vaderSentiment nltk

# + 全機能
pip install -r requirements.txt
```
