# Output Schema — playbooks ↔ reporters の標準インターフェース

すべての `playbooks/*.py` は `AnalysisResult` を返す。すべての `reporters/*.py` は `AnalysisResult` を受け取って各フォーマットに変換する。

これにより **分析の種類とレポート形式が直交**し、新しい分析を追加してもレポーター側の変更不要、新しいフォーマットを追加してもプレイブック側の変更不要。

---

## AnalysisResult スキーマ

`scripts/common/schema.py` で定義:

```python
from dataclasses import dataclass, field
from typing import Any, Literal
import pandas as pd


@dataclass
class KPI:
    name: str                       # "VIP顧客数"
    value: float | int | str        # 142
    unit: str = ""                  # "人" / "%" / "¥"
    change: str = ""                # "+12% vs 前月"
    direction: Literal["up", "down", "neutral"] = "neutral"


@dataclass
class Table:
    name: str                       # "RFMスコア表"
    df: pd.DataFrame                # データ本体
    description: str = ""           # 表の説明（1-2文）
    highlight_rows: list[int] = field(default_factory=list)  # 強調表示する行インデックス


@dataclass
class Chart:
    name: str                       # "セグメント別分布"
    type: Literal["bar", "line", "scatter", "histogram", "heatmap", "pie", "box", "funnel", "survival", "network"]
    data: dict                      # plotly figure dict OR matplotlib保存先 OR 構造化データ
    description: str = ""
    fig_path: str = ""              # 保存済み画像へのパス（matplotlib出力時）


@dataclass
class Recommendation:
    title: str                      # "VIP顧客向けにロイヤルティプログラムを設計"
    rationale: str                  # 「VIPクラスタの平均購入回数が一般の3.2倍...」
    priority: Literal["high", "medium", "low"] = "medium"


@dataclass
class AnalysisResult:
    analysis_type: str              # "rfm" / "ltv" / ... 単一プレイブックの結果
    summary: dict                   # {"headline": KPI, "highlights": [str], "recommendations": [Recommendation]}
    tables: list[Table] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    methodology: str = ""           # 使用した手法の説明（経営層レポート用）
    metadata: dict = field(default_factory=dict)  # 入力ファイル名・実行日時・パラメタ等
```

---

## 複数分析を1レポートにまとめる場合

`analyze.py --type rfm,ltv,retention` のように複数指定された場合、各 playbook の結果を `MultiAnalysisResult` でラップする:

```python
@dataclass
class MultiAnalysisResult:
    title: str                              # "顧客行動分析レポート"
    results: list[AnalysisResult]           # 各分析の結果
    overall_summary: dict                   # 横串のサマリー（複数分析を統合した発見）
    metadata: dict
```

reporters/*.py は両方を受け取れる:
- `AnalysisResult` 単独 → 1レポート分のテンプレートで出力
- `MultiAnalysisResult` → 各分析がセクションとして配置されたレポート

---

## レポート出力構造

### Excel (.xlsx) — デフォルト

```
Sheet "Summary"        ─ Executive summary（headline KPI + highlights + recommendations）
Sheet "Charts"         ─ 全チャートを画像で配置 + 説明
Sheet "<分析名>_Tables" ─ 各分析の詳細表（複数表は1シートにまとめる）
Sheet "Raw Data"       ─ 元データのサンプル（先頭1000行）
Sheet "Methodology"    ─ 各分析の手法説明
```

### Word (.docx) — 経営層向け

```
Page 1: タイトル + エグゼクティブサマリー
Page 2-N: 各分析を章として配置（章タイトル + 図表 + 説明）
Page Last: Methodology + Appendix
```

### HTML — 対話型ダッシュボード

- 単一HTMLファイル（plotly.js を CDN から読込）
- ナビゲーションサイドバー + 各分析のセクション
- すべてのチャートが対話可能（zoom / hover / filter）

### PDF

- HTML をベースに WeasyPrint or playwright で PDF 化
- ページ区切りを意識したレイアウト

---

## サンプル AnalysisResult（RFMの場合）

```python
AnalysisResult(
    analysis_type="rfm",
    summary={
        "headline": KPI(name="VIP顧客", value=142, unit="人", change="+12% vs 前月", direction="up"),
        "highlights": [
            "全顧客 1,234 人を 5 セグメントに分類",
            "VIP（R高×F高×M高）は 142 人で全体の 11.5%",
            "離脱リスク（R低×F高）は 89 人 — 早急なリエンゲージ施策が必要"
        ],
        "recommendations": [
            Recommendation(
                title="VIP顧客向けロイヤルティプログラム",
                rationale="VIPは平均購入回数が一般の3.2倍。優遇施策で囲い込み効果が高い",
                priority="high"
            ),
            Recommendation(
                title="離脱リスク層へのリエンゲージキャンペーン",
                rationale="89人のR低×F高層は元々ヘビーユーザー。離脱前に介入すべき",
                priority="high"
            )
        ]
    },
    tables=[
        Table(name="RFMスコア表", df=rfm_df, description="全顧客のRFMスコアとセグメント割当"),
        Table(name="セグメント別統計", df=segment_stats_df, description="各セグメントの規模・平均値")
    ],
    charts=[
        Chart(name="セグメント分布", type="pie", data={...}, description="..."),
        Chart(name="RFM散布図", type="scatter", data={...}, description="...")
    ],
    methodology="RFM (Recency, Frequency, Monetary) スコアリング後、エルボー法で最適クラスタ数を決定し K-means でセグメンテーション。",
    metadata={"input_file": "sales.csv", "n_customers": 1234, "analysis_date": "2026-05-04"}
)
```
