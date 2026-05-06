# Claude Skills Pack

Claude Code で使える、現場ですぐ役立つ **5 つの Skill** を厳選して配布するパッケージです。

役職・職種を選ばず使えるよう「データ分析」「研修資料作成」「Web 実装」「UI デザイン」「図の作成」を 1 本ずつカバーしています。

---

## 含まれる 5 つの Skill

| Skill | 用途 | 出力 |
|---|---|---|
| **[data-analyst](skills/data-analyst/)** | CSV/Excel/JSON を渡すと、計画モード (ヒアリング → 分析計画 → 実行 → AI 評価) で Word / Excel / PowerPoint レポートを生成 | docx / xlsx / pptx / html |
| **[training-deck](skills/training-deck/)** | テーマを伝えると、研修動画 / ライブ研修 / 自習教材 のスライドデッキ pptx を「ヒアリング → 構成設計 → 進行台本 → 13 枚 pptx + スピーカーノート + 進行台本 .md」で生成 | pptx (6-17 枚可変) + script.md |
| **[sitemap-search](skills/sitemap-search/)** | Web サイトに「サイトマップ」「Cmd+K サイト内検索」「困った人向けナビ」を実装するためのコードパターン集 | React / Next.js / Vanilla JS のテンプレ |
| **[liftkit-design-principles](skills/liftkit-design-principles/)** | 黄金比 (φ = 1.618) ベースのデザインシステム原則を、CSS / Tailwind プロジェクトに適用 | デザイントークン定義 (CSS変数 / Tailwind config) |
| **[drawio](skills/drawio/)** | フローチャート・ER図・アーキテクチャ図などを `.drawio` ファイル + PNG/SVG/PDF (XML 埋め込み) で生成 | .drawio / .png / .svg / .pdf |

---

## 役職別の入口ガイド

「自分は何から触ればいい？」と迷ったら以下を参考に:

| 役職・職種 | おすすめの最初の 1 本 | 次に試すと良い |
|---|---|---|
| 営業 / マーケ / 経営支援 | **data-analyst** (KPI を docx レポートに) | training-deck (社内勉強会で使う) |
| 講師 / 研修担当 / 教育 | **training-deck** (テーマから研修1本ぶん pptx) | data-analyst (受講者アンケート分析) |
| Web 開発者 (フロント) | **sitemap-search** (案件ですぐ使える) | liftkit-design-principles (デザイン土台) |
| UI / UX デザイナー | **liftkit-design-principles** (黄金比トークン化) | sitemap-search (Cmd+K の参考実装) |
| 全員 | **drawio** (図がほしい時にいつでも) | — |

---

## インストール

詳細は **[INSTALL.md](INSTALL.md)** を参照してください。最短ルートは:

```bash
git clone https://github.com/itoksk/claude-skills-pack ~/.claude-skills-pack
cd ~/.claude-skills-pack
./install.sh
```

`install.sh` は 5 つの Skill を `~/.claude/skills/` にシンボリックリンクで配置します。
リポジトリを更新すると即時反映されるので、`git pull` で最新版を取り込めます。

各 Skill は依存ライブラリが異なるので、必要なものだけ入れる方式で OK:

| Skill | 必要な依存 |
|---|---|
| data-analyst | Python 3.10+ / pandas / scikit-learn / lifelines / matplotlib / openpyxl ほか |
| training-deck | Node.js 18+ / pptxgenjs / react / react-dom / react-icons / sharp |
| drawio | drawio CLI (`brew install --cask drawio` または npm 版) |
| sitemap-search | (なし — コードテンプレを採用するだけ) |
| liftkit-design-principles | (なし — デザイン参照型) |

---

## 使い方の例

### data-analyst で売上分析
```bash
claude
> /data-analyst sales.csv
# → ヒアリング 5 問 → 分析計画 → 実行 → AI 評価 → Word / Excel 自動生成
```

### training-deck で研修スライド
```bash
claude
> /training-deck "AI議事録ツールで会議メモを社内Slackに自動共有"
# → 5 問のヒアリング → 13 枚の編集マガジン風 pptx + 進行台本 .md
```

### drawio でフローチャート
```bash
claude
> /drawio png "ログインフローを図にして"
# → login-flow.drawio.png (XML 埋め込み・再編集可)
```

### sitemap-search でサイト内検索
```bash
claude
> /sitemap-search react --keyboard --context-nav
# → サイトマップ + Cmd+K + 困りごとから探す ナビの実装テンプレ
```

### liftkit-design-principles でデザイントークン
```bash
claude
> /liftkit-design-principles --target=tailwind --with-dark-mode
# → tailwind.config.js の extend と CSS 変数定義を提案
```

---

## 紹介スライド

このパックの紹介スライドを `presentations/` に同梱しています:

- `presentations/intro.pptx` — 14 枚の編集マガジン調デッキ (PowerPoint で開ける)
- `presentations/intro.script.md` — 進行台本 (7 セクション構成)
- `presentations/intro.data.json` — 上記の元データ

このデッキは、本パックに含まれる **`training-deck` 自身** で生成しています。

「Skill から成果物まで一気通貫で作れる」ことのデモを兼ねており、社内勉強会・配布告知・ブログ素材としてそのまま使えます。

---

## 設計思想

Anthropic 公式 [skill-creator](https://github.com/anthropics/skills) のベストプラクティスに従っています:

- **Progressive Disclosure**: SKILL.md は薄く、詳細は references/ に
- **scripts/ で決定的処理**: data-analyst (Python) / training-deck (Node.js) は再現性のある処理を script に
- **document-skills:pptx 連携**: training-deck は document-skills:pptx を呼んだ高品質出力にも対応
- **文字重なり / はみ出し対策**: 字数チェッカで生成前に阻止
- **配布前提の自己完結**: 各 skill は他 skill に依存せず単独で動作

---

## ライセンス

このパック自体は **MIT License** で配布します ([LICENSE](LICENSE))。

ただし `liftkit-design-principles` は **[Chainlift/liftkit](https://github.com/Chainlift/liftkit) (Apache-2.0)** からデザイン数学を抽出した派生物です。Apache-2.0 の条項に従い、クレジットは [NOTICE](NOTICE) を参照してください。

---

## 由来 / 関連リポ

このパックは [itoksk/skills-set](https://github.com/itoksk/skills-set) (筆者の 30 本超の Skill コレクション) から、配布向けに 5 本を厳選 + 整備したものです。

更新方針:
- このリポは **配布安定版** として、機能追加よりも完成度を優先
- 実験的な新スキルは skills-set 側で開発し、安定したものを取り込み

---

## 報告 / 質問

issue またはプルリクエストでお寄せください。
