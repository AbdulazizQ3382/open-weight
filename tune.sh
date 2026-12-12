#!/bin/bash
# Tries several N_CPU_MOE values and reports generation speed, prompt speed and VRAM for each.
# Usage: bash tune.sh 30 26 22 18      (the server must not be running)
cd "$HOME/open-weight"
pkill -x llama-server 2>/dev/null; sleep 2
LONG=$(python3 -I -c 'print(" ".join(["The quick brown fox jumps over the lazy dog near the river bank."]*120))')
REQ_GEN='{"messages":[{"role":"user","content":"Write a 250-word story about a lighthouse keeper."}],"max_tokens":300,"temperature":0.7,"chat_template_kwargs":{"enable_thinking":false}}'
REQ_PP=$(python3 -I -c 'import json,sys; print(json.dumps({"messages":[{"role":"user","content":sys.argv[1]+"\nSummarize in one line."}],"max_tokens":20,"chat_template_kwargs":{"enable_thinking":False}}))' "$LONG")

printf "%-10s %-12s %-14s %-10s\n" N_CPU_MOE "gen tok/s" "prompt tok/s" "VRAM MiB"
for N in "$@"; do
  N_CPU_MOE=$N ./run-server.sh > tune-$N.log 2>&1 &
  ok=0
  for i in $(seq 1 90); do
    grep -q 'listening on' tune-$N.log && { ok=1; break; }
    pgrep -x llama-server >/dev/null || break
    sleep 2
  done
  if [ $ok = 0 ]; then
    printf "%-10s FAILED: %s\n" "$N" "$(grep -iE 'out of memory|error' tune-$N.log | head -1 | cut -c1-90)"
    pkill -x llama-server; sleep 2; continue
  fi
  post() { curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' -d "$1"; }
  post "$REQ_GEN" >/dev/null                                   # warm-up
  G=$(post "$REQ_GEN" | python3 -I -c 'import sys,json; print("%.1f" % json.load(sys.stdin)["timings"]["predicted_per_second"])')
  P=$(post "$REQ_PP"  | python3 -I -c 'import sys,json; t=json.load(sys.stdin)["timings"]; print("%.0f (%d tok)" % (t["prompt_per_second"], t["prompt_n"]))')
  V=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)
  printf "%-10s %-12s %-14s %-10s\n" "$N" "$G" "$P" "$V"
  pkill -x llama-server; sleep 3
done
rm -f tune-*.log
