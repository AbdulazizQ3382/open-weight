#!/bin/bash
# Runs a command inside a bubblewrap sandbox that can only see ONE project folder.
#
#   worker/sandbox.sh <project-dir> <command> [args...]
#
# Inside the sandbox:
#   - Your home folder is an empty, throwaway folder. Hidden from the worker: ~/.ssh, ~/.config/gh (GitHub token),
#     ~/.gemini (Antigravity login), ~/.config/opencode (your own opencode + its service password), ~/.aws,
#     ~/.claude, shell history, every other project, and the Windows drives (/mnt/c, /mnt/d).
#   - Read-write: only <project-dir>, plus the worker's own opencode state (worker/state/, separate from yours).
#   - Read-only: the system (/usr, /etc), the opencode program, and the worker's opencode config.
#   - Network: shared, because the worker must reach the local model at 127.0.0.1:8080.
#     Network commands (curl, wget, ssh, git push, pip install...) are blocked by the worker's opencode rules instead.
#   - Separate process space: it can't see or signal your other programs.
set -euo pipefail
[ $# -ge 2 ] || { echo "usage: $0 <project-dir> <command> [args...]" >&2; exit 2; }
PROJECT="$(realpath "$1")"; shift
H="$HOME"
W="$H/open-weight/worker"
S="$W/state"
mkdir -p "$S/share" "$S/cache" "$S/state" "$S/home-scratch"
# Seed the worker's opencode cache once from yours (provider packages), so it can start offline.
if [ ! -e "$S/cache/.seeded" ] && [ -d "$H/.cache/opencode" ]; then
  cp -a "$H/.cache/opencode/." "$S/cache/" 2>/dev/null || true
  touch "$S/cache/.seeded"
fi

args=(
  --die-with-parent --new-session
  --unshare-pid --unshare-ipc --unshare-uts --unshare-cgroup-try
  --clearenv
  # System, read-only
  --ro-bind /usr /usr
  --symlink usr/bin /bin --symlink usr/sbin /sbin --symlink usr/lib /lib --symlink usr/lib64 /lib64
  --ro-bind /etc /etc
  --proc /proc --dev /dev
  --tmpfs /tmp --tmpfs /run --tmpfs /var
  # Home: empty throwaway, then only what the worker needs
  --tmpfs "$H"
  --ro-bind "$H/.opencode" "$H/.opencode"
  --ro-bind "$W/opencode-config" "$H/.config/opencode"
  --bind "$S/share" "$H/.local/share/opencode"
  --bind "$S/cache" "$H/.cache/opencode"
  --bind "$S/state" "$H/.local/state/opencode"
  # The one project folder, read-write
  --bind "$PROJECT" "$PROJECT"
  --chdir "$PROJECT"
  --setenv HOME "$H"
  --setenv USER "${USER:-worker}"
  --setenv PATH "/usr/local/bin:/usr/bin:$H/.opencode/bin"
  --setenv LANG "${LANG:-C.UTF-8}"
  --setenv TERM dumb
  --setenv OPENCODE_DISABLE_AUTOUPDATE 1
  --setenv OPENCODE_DISABLE_CLAUDE_CODE 1
)
exec bwrap "${args[@]}" "$@"
