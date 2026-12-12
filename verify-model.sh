#!/bin/bash
# Checks the downloaded files against the SHA-256 checksums Hugging Face publishes.
set -uo pipefail
cd "$HOME/open-weight/models"
curl -s "https://huggingface.co/api/models/AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF/tree/main" \
| python3 -I -c '
import sys, json
for f in json.load(sys.stdin):
    lfs = f.get("lfs")
    if lfs and f["path"].startswith("Qwen4-35B-A3B-Uncensored-") and ("Q4_K_M" in f["path"] or "Repair" in f["path"]):
        print(lfs["oid"], f["path"], f["size"])
' > /tmp/expected.txt
ok=1
while read -r sha name size; do
  [ -f "$name" ] || { echo "MISSING  $name"; ok=0; continue; }
  have=$(stat -c %s "$name")
  [ "$have" = "$size" ] || { echo "SIZE BAD $name ($have != $size)"; ok=0; continue; }
  got=$(sha256sum "$name" | cut -d" " -f1)
  if [ "$got" = "$sha" ]; then echo "OK       $name"; else echo "HASH BAD $name"; ok=0; fi
done < /tmp/expected.txt
rm -f /tmp/expected.txt
[ $ok = 1 ] && echo "ALL FILES VERIFIED" || echo "SOME FILES FAILED: rerun download-model.sh after deleting the bad file"
