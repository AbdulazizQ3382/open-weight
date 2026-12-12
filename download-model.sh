#!/bin/bash
# Downloads AtomicChat's Qwen4-35B-A3B Uncensored GGUF (AD-Q4_K_M, v6) plus the small Repair LoRA.
# Resumable: if it stops, just run it again and it continues where it left off.
#
#   shard 1  (24.5 GB)  the model itself: attention, experts, etc.
#   shard 2  (14.1 GB)  the n-gram lookup table ("PLE"). Read lazily from disk, barely uses RAM.
#   LoRA     ( 4 MB)    optional "Repair" adapter that makes answers shorter/faster
set -euo pipefail
REPO="AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF"
FILES=(
  "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M-00001-of-00002.gguf"
  "Qwen4-35B-A3B-Uncensored-AD-Q4_K_M-00002-of-00002.gguf"
  "Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf"
)
DIR="$HOME/open-weight/models"
mkdir -p "$DIR"

for FILE in "${FILES[@]}"; do
  URL="https://huggingface.co/$REPO/resolve/main/$FILE"
  WANT=$(curl -sIL "$URL" | grep -i '^x-linked-size:\|^content-length:' | tail -1 | tr -dc '0-9')
  HAVE=$(stat -c %s "$DIR/$FILE" 2>/dev/null || echo 0)
  if [ -n "$WANT" ] && [ "$HAVE" = "$WANT" ]; then
    echo "== $FILE already complete"
    continue
  fi
  echo "== Downloading $FILE"
  curl -L --fail -C - --retry 5 --retry-delay 5 -o "$DIR/$FILE" "$URL"
done

echo "DOWNLOAD DONE:"
ls -lh "$DIR"
