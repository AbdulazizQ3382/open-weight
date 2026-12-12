#!/bin/bash
# Starts llama-server with Qwen4-35B-A3B Uncensored (AtomicChat AD-Q4_K_M) + Repair LoRA.
# Open http://localhost:8080 in your Windows browser (WSL forwards localhost).
#
# Tuning (pass as env vars, e.g.  N_CPU_MOE=24 ./run-server.sh):
#   N_CPU_MOE  how many of the 40 layers keep their MoE experts in system RAM.
#              Lower = more on the GPU = faster, until VRAM runs out (then raise it).
#   CTX        context length in tokens.
#
# -np 1: ONE slot, so a single conversation always gets the whole context. With the default 4 slots the
# 64k KV cache is shared, cached old conversations fill it, and long worker tasks fail with
# "Context size has been exceeded" (seen 12 Dec 2026: a worker retried 7 times for 25 minutes).
# Other requests (browser chat, opencode side-requests) simply wait their turn.
set -euo pipefail
cd "$HOME/open-weight"
N_CPU_MOE="${N_CPU_MOE:-30}"
CTX="${CTX:-65536}"   # 64k: opencode needs room for its ~5.5k-token instructions; costs only ~0.4 GB VRAM
# Open shard 1; llama.cpp finds shard 2 (the n-gram table) next to it automatically.
MODEL="models/Qwen4-35B-A3B-Uncensored-AD-Q4_K_M-00001-of-00002.gguf"
LORA="models/Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf"

LORA_ARGS=()
[ -f "$LORA" ] && LORA_ARGS=(--lora "$LORA")

exec llama.cpp/build/bin/llama-server \
  -m "$MODEL" \
  "${LORA_ARGS[@]}" \
  --load-mode mmap --lazy-mode on \
  -ngl 99 \
  --n-cpu-moe "$N_CPU_MOE" \
  -c "$CTX" \
  -np 1 \
  -fa on \
  --cache-type-k q8_0 --cache-type-v q8_0 \
  -t 8 \
  --jinja \
  --temp 0.7 --top-k 20 --top-p 0.9 --min-p 0 \
  --host 127.0.0.1 --port 8080 \
  "$@"
