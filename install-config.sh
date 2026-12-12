#!/bin/bash
# Copies this repo's config files into place. Existing files that differ are backed up as *.bak first.
#   opencode:     ~/.config/opencode/opencode.json          (local llama.cpp provider)
#   Antigravity:  ~/.gemini/config/mcp_config.json           (registers the opencode worker)
#                 ~/.gemini/config/agents/lead.md            (the lead agent)
#   Windows WSL:  C:\Users\<you>\.wslconfig                  (only with --wslconfig; needs `wsl --shutdown` after)
#
# Expects this repo at ~/open-weight (the worker and lead scripts use that path).
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
[ "$REPO" = "$HOME/open-weight" ] || echo "Warning: repo is at $REPO, but the scripts expect $HOME/open-weight"

place() {  # place <source-file> <destination>
  local src="$1" dst="$2"
  mkdir -p "$(dirname "$dst")"
  if [ -f "$dst" ] && ! cmp -s "$src" "$dst"; then
    cp "$dst" "$dst.bak"; echo "backed up  $dst -> $dst.bak"
  fi
  cp "$src" "$dst"; echo "installed  $dst"
}

place "$REPO/config/opencode/opencode.json"           "$HOME/.config/opencode/opencode.json"
place "$REPO/config/antigravity/agents/lead.md"       "$HOME/.gemini/config/agents/lead.md"
tmp=$(mktemp); sed "s#__HOME__#$HOME#g" "$REPO/config/antigravity/mcp_config.json" > "$tmp"
place "$tmp" "$HOME/.gemini/config/mcp_config.json"; rm -f "$tmp"

if [ "${1:-}" = "--wslconfig" ]; then
  WINHOME=$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')")
  place "$REPO/config/windows/wslconfig" "$WINHOME/.wslconfig"
  echo "Run 'wsl --shutdown' in Windows PowerShell to apply the WSL memory settings."
fi

chmod +x "$REPO"/*.sh
echo "Done. If opencode is running, run: opencode reload"
