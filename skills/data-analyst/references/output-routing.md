# Output Routing — 読み手 / 目的 → ドキュメント形式 + skill のマッピング

ヒアリング Q1 (読み手) と Q5 (希望フォーマット) の組み合わせを document-skills の選択に変換するルール。

---

## 基本ルーティング

| 読み手 / 目的 | 主成果物 | 補助成果物 | 使う document-skills |
|---|---|---|---|
| 経営層 / 取締役 / CFO | docx (4-6ページ) | pptx (会議用) | `document-skills:docx`, `document-skills:pptx` |
| 事業部長 / 役員 | docx (6-10ページ) | pptx | `document-skills:docx`, `document-skills:pptx` |
| マーケ / 営業 マネージャー | docx (主) | xlsx (詳細) | `document-skills:docx`, `document-skills:xlsx` |
| マーケ / 営業 担当者 | xlsx (主) | docx (要点) | `document-skills:xlsx`, `document-skills:docx` |
| データチーム / 分析者 | xlsx + json | (必要なら docx) | `document-skills:xlsx` (もしくは Python xlsx reporter で十分) |
| 共有・公開用 | pdf | docx | `document-skills:pdf` (docx → pdf) |
| プレゼン (会議発表) | pptx (10-15枚) | docx (補足資料) | `document-skills:pptx` |
| インタラクティブ探索 | HTML | json | Python html reporter (Plotly) |

---

## 各フォーマットの構成テンプレ

### docx (経営層・マネージャー向け)

`document-skills:docx` を使い、AnalysisResult の JSON と AI 評価テキストを渡す。標準構成:

```
[表紙]
- タイトル: 「<課題> 分析レポート」
- サブタイトル: 「<読み手>向け / 作成日 / 期限」

[Page 1] エグゼクティブサマリー
- 主要KPI 3つ (各 AnalysisResult の headline KPI から抽出)
- 一目で分かるグラフ 1枚

[Page 2] 🤖 AIによる総合所見
- ai-synthesis-template.md に従って書かれた総合評価
- 3つの要点 (Why / What / How)
- 期限内の決断への提案

[Page 3-N] 各分析の詳細
- 各 AnalysisResult ごとに 1-2 ページ
  - やさしい解説 (plain_explanation 全文)
  - 主要発見 (highlights)
  - 推奨アクション (recommendations)
  - 主要グラフ 1-2 枚

[Page Last] 用語の意味
- glossary を全部展開

[Appendix] 手法
- 各分析の methodology (技術的詳細)
```

### pptx (会議発表 / 経営層向け)

`document-skills:pptx` を使う。標準構成 (10-15枚):

```
1. タイトルスライド
2. 結論 (1スライドで要点を3つ)
3. 課題提示 (なぜ今これを見るのか)
4-5. データ概観 (規模・期間・対象)
6-N. 主要分析の発見 (1分析 = 2-3 スライド)
   - スライドA: 何が分かったか + 主要グラフ
   - スライドB: 提言・次のアクション
N+1. AIによる総合所見
N+2. 期限内の意思決定への提案
N+3. 詳細データへの導線 (xlsx / docx の場所)
最後. Appendix (用語集 + 手法)
```

各スライドは「**1スライド1メッセージ**」の原則。文字は最小限、グラフ重視。

### xlsx (データチーム・担当者向け)

`document-skills:xlsx` か Python の xlsx reporter (どちらでもOK)。

document-skills:xlsx を使う方が美しく仕上がる場合が多い。Python reporter は CI 自動化向け。

標準構成 (シート):
1. **Summary**: KPI ダッシュボード、AI評価サマリ
2. **やさしい解説**: 各分析の plain_explanation 全文
3. **用語の意味**: glossary
4. **{各分析}_Tables**: 詳細データ
5. **Charts**: 全グラフ
6. **Methodology**: 手法詳細
7. **Raw Data Sample**: 元データ抜粋

### pdf (公開・印刷)

`document-skills:pdf` で docx を経由して PDF 化。

docx と同じ構成だが、ページ区切りや印刷時の見やすさを優先。

### HTML (インタラクティブ)

Python の html reporter (Plotly 単一ファイル)。document-skills は使わない (Plotly 対応のため)。

---

## Claude が document-skills を呼ぶ手順

1. `analyze.py --format json --output /tmp/result.json` で JSON 出力
2. JSON を読んで AI 評価を生成 (`ai-synthesis-template.md` 参照)
3. document-skills を Skill ツールで起動:

```python
# 例: docx を作る場合
Skill(skill="document-skills:docx", args="""
作成するドキュメント:
- タイトル: 「顧客離脱分析レポート」
- 読み手: マーケティング担当者
- 形式: 6ページの docx

内容: /tmp/result.json の以下を取り込んで構成:
1. エグゼクティブサマリー (results[*].summary.headline を抽出)
2. AI総合所見 (以下のテキストを使用):
<AI評価テキスト>

3. 各分析の詳細 (results[*] を順に展開)
   各分析ごとに:
   - plain_explanation を冒頭に
   - charts[] のうち主要なものを埋め込み
   - tables[] のサンプルを表で挿入
   - recommendations を箇条書き

4. 用語の意味 (results[*].glossary を統合・重複除去)

5. Appendix: methodology (results[*].methodology)

デザイン要件:
- 経営層向けのクリーンな見た目
- グラフは大きめに、各ページに1枚程度
- 用語の意味は専門用語に出会ったら参照できるよう末尾に
""")
```

document-skills 側がレイアウト・色・タイポを整える。Claude はコンテンツ構成だけ指示する。

---

## 例: ヒアリング結果から実際の指示まで

ユーザーの回答が:
- Q1: b (事業部長)
- Q2: b (顧客離脱を減らしたい)
- Q5: a (Word)

→ ルーティング:
- 主成果物: `document-skills:docx` で 6-10 ページの docx
- 補助: なし (Q5 で a だけ指定されたので)

→ Claude の動き:
1. `--type retention,rfm` で実行 (goal-to-analysis.md より)
2. JSON 出力
3. AI評価テキスト生成
4. `document-skills:docx` を起動して上記 docx 構成テンプレで作成
5. ユーザーに完成パスを報告

---

## 注意: ファイルサイズと実用性

- docx: 6-10 ページ目安。長すぎるとビジネス的に読まれない。
- pptx: 10-15 枚目安。会議発表の標準。
- xlsx: シート数 7-10 まで。多すぎるとどこを見るか迷う。
- pdf: docx 経由で生成 (印刷向け)。
- html: 単一ファイル、CDN 経由 Plotly。

「より詳しく」と言われたらシート/ページを追加するが、デフォルトは上記サイズに抑える。
