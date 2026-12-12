#!/bin/bash
# Starts the Antigravity CLI as the LEAD (Gemini 4 Neon), which delegates all coding to
# ONE opencode worker (local Qwen4 via llama.cpp) through the run_worker MCP tool.
#
# Usage:  cd ~/your-project && ~/open-weight/lead.sh            (interactive)
#         ~/open-weight/lead.sh -p "Add input validation to app.py"   (one-shot)
#
# Env overrides:  LEAD_EFFORT=high   (low|medium|high|xhigh: Neon's thinking level)
#                 LEAD_MODEL=gemini-4-neon-high   (any ID from `agy models`; overrides LEAD_EFFORT)
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
LEAD_EFFORT="${LEAD_EFFORT:-high}"
LEAD_MODEL="${LEAD_MODEL:-gemini-4-neon-$LEAD_EFFORT}"

# The worker needs the local model server. Start it in the background if it isn't running.
if ! curl -sf http://127.0.0.1:8080/health >/dev/null; then
  echo "Local model server not running; starting it (log: ~/open-weight/server.log)..."
  (cd "$HOME/open-weight" && nohup ./run-server.sh > server.log 2>&1 &)
  for i in $(seq 1 60); do curl -sf http://127.0.0.1:8080/health >/dev/null && break; sleep 2; done
  curl -sf http://127.0.0.1:8080/health >/dev/null || { echo "Server failed to start; see ~/open-weight/server.log"; exit 1; }
  echo "Local model server is up."
fi

# Allow the lead to call the worker tool without asking every time (this session only, not saved).
SESSION_SETTINGS='{"permissions":{"allow":["mcp(opencode-worker/run_worker)"]}}'

exec agy --agent lead --model "$LEAD_MODEL" --settings "$SESSION_SETTINGS" "$@"
