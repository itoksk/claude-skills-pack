"""CRO framework — strategic conversion-rate optimization checklist (process, not computation).

Unlike other playbooks this one returns a structured checklist + framework rather than
a statistical computation. It pairs naturally with `funnel` to translate quantitative
findings into a prioritized testing roadmap. See references/cro-framework.md.
"""
from __future__ import annotations

import pandas as pd

from common.chart_helpers import bar_chart
from common.plain_language import get_glossary_subset
from common.schema import AnalysisResult, KPI, PlainExplanation, Recommendation, Table


_OBJECTION_FRAMEWORK = [
    ("信頼性", "事業者として信用できるのか", "実績数値、企業ロゴ、メディア掲載、レビュー数"),
    ("関連性", "自分の課題を解決してくれるか", "ペルソナ別の Hero コピー、課題明示、Before/After"),
    ("価値", "金額に見合う価値があるか", "ROI事例、ベネフィット定量化、競合比較"),
    ("リスク", "失敗したらどうなるか", "返金保証、トライアル、解約簡便性、SLA"),
    ("緊急性", "今すぐやる理由はあるか", "期間限定、在庫表示、社会的証明（XX人が選択中）"),
    ("使いやすさ", "難しくないか", "導入時間、3ステップ説明、デモ動画"),
]

_PERSUASION_ASSETS = [
    "ヒーロー（First Impression）— 1秒で価値が伝わるか",
    "見出しコピー — ベネフィットが明示されているか",
    "ソーシャルプルーフ — 顧客ロゴ・実績数・レビュー",
    "可視化された結果 — 数字・グラフ・事例",
    "FAQ — よくある不安への先回り",
    "CTA — 文言・色・配置が際立っているか",
    "プライシング — 価格構造の透明性",
    "サポート/連絡先 — 「困ったらすぐ聞ける」感",
]

_TEST_HYPOTHESIS_TEMPLATE = (
    "[ターゲットセグメント] が [ファネルステップ] で [離脱要因の仮説] を感じているなら、"
    "[変更内容] によって [予測される影響] が起きる。"
)


def run(df: pd.DataFrame, profile, params: dict) -> AnalysisResult:
    n_rows = len(df) if df is not None else 0

    headline = KPI(
        name="CROフレームワーク",
        value="6 反論軸 × 8 説得要素",
        change="計算ではなく戦略チェックリスト",
    )

    highlights = [
        "Karl Blanks & Ben Jesson『Making Websites Win』の方法論をベースに反論/カウンター/説得要素を体系化",
        "ファネル分析（funnel）と組み合わせて『どのステップを』『なぜ』『どう改善するか』を結びつける",
        "テスト仮説テンプレで A/B 検証を立案 → ab playbook で検定",
    ]

    recommendations = [
        Recommendation(
            title="ファネル分析と組み合わせて改善優先度を決める",
            rationale="funnel playbook で離脱が大きいステップを特定し、CROフレームワークで原因を仮説化、ab playbook で検証",
            priority="high",
        ),
        Recommendation(
            title="6つの反論軸でランディングページを監査",
            rationale="信頼性 / 関連性 / 価値 / リスク / 緊急性 / 使いやすさ — 各軸でカウンター施策が用意されているか確認",
            priority="medium",
        ),
        Recommendation(
            title="8つの説得要素チェックリストでLP監査",
            rationale="ヒーロー / ソーシャルプルーフ / FAQ / CTA など、欠けている要素は機会損失",
            priority="medium",
        ),
    ]

    objection_df = pd.DataFrame(_OBJECTION_FRAMEWORK,
                                  columns=["反論軸", "顧客の不安", "カウンター施策"])
    persuasion_df = pd.DataFrame({"説得要素": _PERSUASION_ASSETS})
    template_df = pd.DataFrame({
        "テンプレート": [_TEST_HYPOTHESIS_TEMPLATE],
        "例": [
            "新規来訪者がサインアップで「価値が分かりにくい」と感じているなら、"
            "ヒーロー直下に Before/After 数値カードを追加することで、"
            "サインアップ完了率が +15% になる。"
        ],
    })

    tables = [
        Table(name="6つの反論軸 × カウンター施策", df=objection_df,
              description="顧客の主要不安と対応する説得要素"),
        Table(name="8つの説得要素チェックリスト", df=persuasion_df,
              description="LP監査時の必須要素"),
        Table(name="テスト仮説テンプレート", df=template_df,
              description="A/Bテスト立案時のテンプレ"),
    ]

    charts = [
        bar_chart(
            name="優先度マトリクス（参考）",
            x=[f"反論{i + 1}: {row[0]}" for i, row in enumerate(_OBJECTION_FRAMEWORK)],
            y=[5, 4, 5, 4, 3, 4],  # サンプル優先度（実運用ではユーザーが入力）
            description="ICEスコアで優先度を決める参考値",
            x_label="反論軸", y_label="優先度（仮）",
        ),
    ]

    plain = PlainExplanation(
        what_we_did=(
            "コンバージョン改善 (CRO: Conversion Rate Optimization) のための『戦略フレームワーク』を提示しました。"
            "計算ベースの分析ではなく、『なぜ買わない/登録しないのか』の仮説生成と "
            "『何を試すべきか』の優先順位付けの考え方です。"
        ),
        what_we_found=(
            "顧客の購入を妨げる『6つの反論軸』(信頼性 / 関連性 / 価値 / リスク / 緊急性 / 使いやすさ) と、"
            "優秀なLPに揃っている『8つの説得要素』を整理しました。"
            "各反論には対応するカウンター施策が存在します。"
        ),
        what_to_do=(
            "(1) ファネル分析でボトルネックを特定 → "
            "(2) このフレームワークで『なぜ離脱しているか』を6軸で仮説化 → "
            "(3) ICE スコア (Impact × Confidence × Ease) で優先度付け → "
            "(4) 上位仮説を A/B テストで検証 → "
            "(5) 勝った変更を本番投入。"
            "1ラウンド回すと、テストする度にユーザー理解が深まります。"
        ),
        caveats=(
            "CRO はあくまで『仮説の質』を上げる手法。"
            "最終判断は実データ (A/Bテストの統計検定) で確認してください。"
            "また仮説生成のもとは『顧客の声』(エグジットアンケート / カスタマーサポートログ / レビュー)。定性データの蓄積が肝です。"
        ),
    )

    return AnalysisResult(
        analysis_type="cro",
        summary={
            "headline": headline,
            "highlights": highlights,
            "recommendations": recommendations,
        },
        tables=tables,
        charts=charts,
        methodology=(
            "Customer-Centric CRO methodology (Karl Blanks & Ben Jesson)。"
            "1) 6つの反論軸で顧客不安を分解、2) 8つの説得要素でLPを監査、"
            "3) テスト仮説テンプレで実験を立案、4) ICE スコアで優先度付け。"
            "詳細は references/cro-framework.md を参照。"
        ),
        plain_explanation=plain,
        glossary=get_glossary_subset(["ファネル", "ボトルネック", "全体 CVR"]),
        metadata={
            "input_file": profile.input_path if profile else None,
            "framework_version": "Blanks-Jesson",
            "n_objection_axes": len(_OBJECTION_FRAMEWORK),
            "n_persuasion_assets": len(_PERSUASION_ASSETS),
        },
    )
