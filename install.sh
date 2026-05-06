#!/usr/bin/env bash
set -euo pipefail

# Claude Skills Pack installer
# 5 つの Skill を ~/.claude/skills/ にシンボリックリンクで配置する。

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="$HOME/.claude/skills"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m'

log()   { echo -e "${GREEN}[OK]${NC} $1"; }
warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
info()  { echo -e "${BLUE}[INFO]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; }

SKILLS=(
  "data-analyst"
  "training-deck"
  "sitemap-search"
  "liftkit-design-principles"
  "drawio"
)

# 1. 配置先ディレクトリ確認
if [ ! -d "$TARGET_DIR" ]; then
  info "Creating $TARGET_DIR ..."
  mkdir -p "$TARGET_DIR"
fi

# 2. 各 Skill を symlink
for skill in "${SKILLS[@]}"; do
  src="$REPO_DIR/skills/$skill"
  dest="$TARGET_DIR/$skill"

  if [ ! -d "$src" ]; then
    error "Source missing: $src"
    continue
  fi

  if [ -L "$dest" ]; then
    rm "$dest"
    ln -s "$src" "$dest"
    log "Updated symlink: $skill"
  elif [ -e "$dest" ]; then
    backup="${dest}.bak.$(date +%Y%m%d%H%M%S)"
    mv "$dest" "$backup"
    warn "Existing $skill backed up to $backup"
    ln -s "$src" "$dest"
    log "Installed (replaced): $skill"
  else
    ln -s "$src" "$dest"
    log "Installed: $skill"
  fi
done

# 3. 完了メッセージ
echo ""
log "Claude Skills Pack installation complete."
echo ""
info "確認方法:"
echo "  ls $TARGET_DIR | grep -E '$(IFS='|'; echo "${SKILLS[*]}")'"
echo ""
info "次のステップ:"
echo "  1. 依存ライブラリをインストール (INSTALL.md を参照)"
echo "  2. 新しい Claude Code セッションを起動"
echo "  3. /data-analyst や /training-deck などで動作確認"
echo ""
info "更新方法:"
echo "  cd $REPO_DIR && git pull   # シンボリックリンクなので即時反映"
echo ""
