# INSTALL — Claude Skills Pack

5 つの Skill を Claude Code で使えるようにする手順です。

## 前提

- macOS / Linux / Windows (WSL) のいずれか
- Claude Code がインストール済み (`claude` コマンドが使える)
- `git` が使える

---

## 1. クローン + インストール (1 コマンド)

```bash
git clone https://github.com/itoksk/claude-skills-pack ~/.claude-skills-pack
cd ~/.claude-skills-pack
./install.sh
```

`install.sh` は 5 つの Skill ディレクトリを `~/.claude/skills/<skill-name>` にシンボリックリンクで配置します。

確認:
```bash
ls ~/.claude/skills/
# data-analyst data-analyst training-deck sitemap-search ... が並んでいれば OK
```

新しい Claude Code セッションで `/data-analyst` などを叩いて起動できます。

### 全部インストールしたくない場合

`install.sh` を実行する代わりに、必要な Skill だけを手動でリンク:

```bash
ln -s ~/.claude-skills-pack/skills/data-analyst ~/.claude/skills/data-analyst
ln -s ~/.claude-skills-pack/skills/training-deck ~/.claude/skills/training-deck
# ... etc
```

---

## 2. 各 Skill の依存ライブラリ

### data-analyst (Python)

```bash
# 必須
pip install pandas numpy scipy scikit-learn statsmodels matplotlib openpyxl python-docx

# 推奨 (高度な分析用)
pip install lifelines lifetimes plotly networkx vaderSentiment fugashi unidic-lite

# プレビュー (xlsx → pdf 変換用、任意)
brew install --cask libreoffice  # macOS
```

または、`requirements.txt` を使って:
```bash
pip install -r ~/.claude-skills-pack/skills/data-analyst/requirements.txt
```

### training-deck (Node.js)

```bash
# Node 18+ が必要
node --version

# pptxgenjs と関連パッケージをグローバルに
npm install -g pptxgenjs react react-dom react-icons sharp

# プレビュー (pptx → pdf → 画像、任意)
brew install --cask libreoffice  # macOS
brew install poppler             # pdftoppm
```

### drawio (CLI)

```bash
# macOS
brew install --cask drawio

# または npm 経由
npm install -g @hediet/drawio-desktop-headless
```

### sitemap-search / liftkit-design-principles

依存なし。Claude が SKILL.md を読んでコードテンプレを提案するだけです。

---

## 3. 動作確認

### data-analyst

```bash
echo "user_id,date,amount
1,2025-01-01,1000
1,2025-02-01,1500
2,2025-01-10,2000" > /tmp/sample.csv

claude
> /data-analyst /tmp/sample.csv --type rfm,ltv --format docx
# → /tmp/sample_report.docx が生成されれば成功
```

### training-deck

```bash
claude
> /training-deck "ChatGPTで定型メールを下書きする方法"
# → ヒアリングが始まる。テーマに沿った 6-15 枚の pptx + script.md が生成されれば成功
```

### drawio

```bash
claude
> /drawio create login flow
# → login-flow.drawio が生成されれば成功
```

### sitemap-search

```bash
claude
> 既存の Next.js プロジェクトで /sitemap-search react を実装したい
# → サイトマップページ + Cmd+K 検索のコードを提案してくれれば成功
```

### liftkit-design-principles

```bash
claude
> /liftkit-design-principles --target=tailwind
# → 黄金比ベースの tailwind.config.js を提案してくれれば成功
```

---

## 4. 更新

```bash
cd ~/.claude-skills-pack
git pull
# シンボリックリンクなので即時反映 (再インストール不要)
```

---

## 5. アンインストール

```bash
# 個別
rm ~/.claude/skills/<skill-name>

# 一括 (このパックの 5 個だけ)
for s in data-analyst training-deck sitemap-search liftkit-design-principles drawio; do
  rm -f ~/.claude/skills/$s
done

# パック自体も削除
rm -rf ~/.claude-skills-pack
```

依存ライブラリ (pptxgenjs / pandas 等) は他の用途でも使うかもしれないので、自動では削除しません。不要なら個別に `pip uninstall` / `npm uninstall -g` してください。

---

## トラブルシューティング

### `claude` コマンドが見つからない
Claude Code をインストールしてください: https://claude.com/claude-code

### `pptxgenjs` が見つからないエラー (training-deck)
```bash
NODE_PATH=$(npm root -g) node ...
```
NODE_PATH を明示するか、ローカルの `node_modules/` に install してください。

### `LibreOffice` (soffice) が見つからない
プレビュー (PDF 変換) は任意機能です。pptx / docx は生成されているはずなので、ファイルを直接 PowerPoint / Word で開けば確認できます。

### スキルが起動しない
```bash
ls -la ~/.claude/skills/<skill-name>
# シンボリックリンクが切れていたら ./install.sh を再実行
```

### 文字化けする (training-deck)
日本語フォント (Hiragino Sans 等) がシステムにインストールされているか確認してください。pptx はフォント名で参照しているだけなので、開く側にフォントが必要です。

---

## さらに詳しく

各 Skill の SKILL.md / references/ に詳細仕様があります。
- `skills/data-analyst/SKILL.md`
- `skills/training-deck/SKILL.md`
- ...

`/skill-name --help` で引数一覧も確認できます。
