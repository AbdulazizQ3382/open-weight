# open-weight

Local **Qwen4-35B-A3B Uncensored** on llama.cpp (Fedora WSL2, RTX 5070 12 GB, 32 GB RAM), used three ways:

1. **Browser chat:** `./run-server.sh`, then http://localhost:8080
2. **opencode** coding agent using the local model
3. **Lead + worker:** Gemini 4 Neon (Antigravity CLI) plans and reviews, and delegates every coding task to **one** opencode worker running the local model (`./lead.sh`)

Measured: about **36 tokens/s** generation and about 410 tokens/s prompt reading.

**Full guide:** [SETUP.md](SETUP.md) covers every step, the measured results, tuning and troubleshooting.

## Quick start (fresh machine)

```bash
git clone <this repo> ~/open-weight && cd ~/open-weight
bash build-llama.sh 2>&1 | tee build.log   # CUDA toolkit pieces + llama.cpp (5–15 min)
bash download-model.sh                     # 38.6 GB, resumable
bash verify-model.sh                       # SHA-256 check
bash install-config.sh --wslconfig         # opencode + Antigravity configs (+ WSL RAM)
./run-server.sh
```

## What's in here

| Path | Purpose |
|---|---|
| `build-llama.sh` | Installs minimal CUDA pieces and builds llama.cpp for `sm_120` |
| `download-model.sh` / `verify-model.sh` | Download the model and check it against Hugging Face's checksums |
| `run-server.sh` | Starts llama-server (64k context, `N_CPU_MOE=30`, lazy n-gram table) |
| `tune.sh` | Benchmarks `N_CPU_MOE` values |
| `lead.sh` | Starts Antigravity as the lead (Gemini 4 Neon) |
| `worker/opencode_worker_mcp.py` | MCP tool `run_worker`: one opencode worker at a time, live log (`worker/live.log`), per-task records (`worker/tasks/`), loop guard |
| `worker/sandbox.sh` | bubblewrap sandbox: the worker sees only its project folder, no secrets, no env vars |
| `worker/opencode-config/` | Worker-only opencode config that blocks web access, `curl`, `ssh`, `git push`, installs, `sudo`... |
| `install-config.sh` | Copies `config/` into `~/.config/opencode`, `~/.gemini/config` (and `.wslconfig`) |
| `config/` | Copies of the opencode, Antigravity and WSL config files |

Not in git: `models/` (download it), `llama.cpp/` (build it), and the worker's logs and task records.

Watch the worker live: `tail -f ~/open-weight/worker/live.log`.
