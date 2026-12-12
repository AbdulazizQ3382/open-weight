# Qwen4-35B-A3B Uncensored on llama.cpp (Fedora WSL + RTX 5070)

Run Qwen's new Qwen4 35B mixture-of-experts model (released 3 Dec 2026) locally, using the uncensored build from AtomicChat.
Only about 3B parameters are used per token, so the GPU holds the attention layers and the context cache while most of the experts sit in system RAM.

| | |
|---|---|
| **Model** | [`AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF`](https://huggingface.co/AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF), quant **AD-Q4_K_M** (v6) + Repair LoRA |
| **Base** | [`Qwen/Qwen4-35B-A3B`](https://huggingface.co/Qwen/Qwen4-35B-A3B). Architecture `qwen4exp`: 40 layers, 256 experts (8 active), mostly linear attention, vision-capable |
| **Engine** | llama.cpp, built from source on 11 Dec 2026 with CUDA 13.2 for the RTX 50-series (`sm_120`) |
| **Hardware** | Ryzen 7 7800X3D · 32 GB DDR5 · RTX 5070 12 GB · Fedora 43 on WSL2 |
| **Folder** | `~/open-weight` inside Fedora (`\\wsl.localhost\fedoralinux-43\home\qannam\open-weight` from Windows) |

## Why there are two model files

Qwen4 adds a large **n-gram lookup table** (`per_layer_token_embd`, also called "PLE").
AtomicChat puts it in its own file:

| File | Size | Where it lives while running |
|---|---|---|
| `...AD-Q4_K_M-00001-of-00002.gguf` | 24.5 GB | The model itself: GPU (about 10 GB) + RAM (the rest of the experts) |
| `...AD-Q4_K_M-00002-of-00002.gguf` | 14.1 GB | The n-gram table. With `--lazy-mode on` llama.cpp reads just the rows it needs **straight from disk**, a few MB at a time. It barely uses RAM. |
| `...Repair-LoRA.gguf` | 4 MB | Optional adapter. The model card says it makes answers about 10–20% shorter and faster. |

So you download **38.6 GB**, but only about 24.5 GB has to fit in GPU + RAM. Keep the files on the Linux disk (`~/open-weight/models`), not `/mnt/c` or `/mnt/d`: the n-gram table is read from disk while it runs, and the Windows drives are much slower from inside WSL.

## Status (12 Dec 2026)

| Step | State |
|---|---|
| WSL RAM raised to 24 GB (`C:\Users\Admin\.wslconfig`) | ✅ Active: `free -g` shows 23 GB RAM + 8 GB swap. |
| CUDA packages and llama.cpp build | ✅ Done. Supports Qwen4 (`qwen4exp`) and `--lazy-mode`; sees the RTX 5070 with about 11 GB free. |
| Model download | ✅ Done. All 3 files pass the SHA-256 check (`verify-model.sh`). |
| Launch script `run-server.sh` | ✅ Tested: loads in about 23 s, answers correctly, tuned to `N_CPU_MOE=30` |

**Everything is set up. To use it: `cd ~/open-weight && ./run-server.sh`, then open http://localhost:8080.**

### Measured on this PC (12 Dec 2026)

| | Result |
|---|---|
| **Generation speed** | **about 36.6 tokens/s** (after warm-up; the very first reply after starting is slower, about 22 tok/s) |
| **Prompt reading** | **about 410 tokens/s** (a 1,700-token prompt takes about 4 s) |
| VRAM used | 10.3 of 12.2 GB (about 1.1 GB of that is Windows) |
| RAM used by the server | about 13 GB (the CPU-side experts from file 1) |
| n-gram table (file 2) in RAM | **0 MB**. It's read lazily from the NVMe, as intended. |

## Files in this folder

| File | What it does |
|---|---|
| `build-llama.sh` | Installs cmake and the compiler, plus **only** the CUDA pieces llama.cpp needs (nvcc, cudart, cuBLAS, NVML). Then clones or updates llama.cpp and builds it. Safe to rerun. |
| `download-model.sh` | Downloads both model files and the LoRA into `models/`. **Resumable**: rerun it and it continues; finished files are skipped. |
| `run-server.sh` | Starts the chat server on http://localhost:8080 |
| `verify-model.sh` | Checks the model files against Hugging Face's SHA-256 checksums (about 1 minute) |
| `tune.sh` | Benchmarks several `N_CPU_MOE` values, e.g. `bash tune.sh 30 27 24` (stop the server first) |
| `build.log`, `download.log`, `server.log` | Output of the last build, download and server run |

---

## Step 1: Apply the WSL RAM setting (Windows PowerShell)

By default WSL gets only half your RAM (about 15 GB). The model needs about 14 GB of RAM for the experts the GPU can't hold, plus room for Linux, so raise it.
The setting is already in `C:\Users\Admin\.wslconfig` (24 GB of RAM, 8 GB swap). Close your Fedora terminals and run:

```powershell
wsl --shutdown
```

Open Fedora again and check:

```bash
free -g        # "Mem: total" should now show about 23
nvidia-smi     # should list the RTX 5070 with 12227 MiB
```

> `wsl --shutdown` stops every running WSL distro and Docker Desktop. Do it when nothing important is running.

## Step 2: Check llama.cpp (in Fedora). Already done, just confirm.

```bash
cd ~/open-weight
tail -1 build.log                                  # BUILD DONE
llama.cpp/build/bin/llama-server --list-devices    # CUDA0: NVIDIA GeForce RTX 5070
```

If either is wrong, rebuild (5–15 minutes):
```bash
bash build-llama.sh 2>&1 | tee build.log
```

## Step 3: Download the model (in Fedora)

38.6 GB in total. At the roughly 5.5 MB/s seen before, that's **about 2 hours**.

```bash
cd ~/open-weight
bash download-model.sh
```

If it stops (network drop, PC sleeps, `Ctrl+C`), run the same command again. It resumes.
It's finished when it prints `DOWNLOAD DONE` and lists three files: about 23G, about 14G and about 3.9M.

> Tip: to let it run while you do other things, use `nohup bash download-model.sh > download.log 2>&1 &` and check on it with `tail -f download.log`.

## Step 4: Start the model

```bash
cd ~/open-weight
./run-server.sh
```

The first load takes 1–2 minutes. Wait for `server is listening on http://127.0.0.1:8080`, then
open **http://localhost:8080** in your Windows browser. Stop the server with `Ctrl+C`.

Check that the n-gram table is being read lazily from disk. While loading, the server output should include a line
mentioning `per_layer_token_embd.weight` and `lazy read enabled`. To search for it, start the server with its output saved to a log:
```bash
./run-server.sh 2>&1 | tee server.log
grep 'per_layer_token_embd.weight.*lazy read enabled' server.log    # run in a second terminal
```

**Use it from other tools.** It speaks the OpenAI API: base URL `http://localhost:8080/v1`, any API key, model name anything.

## Step 5: Tuning (already done, results below)

The key setting is **`N_CPU_MOE`**: how many of the 40 layers keep their experts in system RAM instead of on the GPU.
Normally a lower number means more experts on the GPU and more speed. Measured on this PC on 12 Dec 2026 (32k context, thinking off):

| N_CPU_MOE | Generation | Prompt reading | VRAM used |
|---|---|---|---|
| **30 ← chosen** | **36.6 tok/s** | **416 tok/s** | 10.3 GB |
| 27 | 36.6 tok/s | 399 tok/s | 11.7 GB (almost full) |
| 24 | 34.1 tok/s | 309 tok/s | 11.9 GB |
| 21 | 10.1 tok/s ❌ | 79 tok/s | full |
| 18 | 8.9 tok/s ❌ | 81 tok/s | full |

**Why lower isn't faster here.** Once VRAM is full, the NVIDIA driver on Windows doesn't report an error. Instead it
quietly spills into system RAM over PCIe ("CUDA sysmem fallback"), and speed falls to about a quarter. **30** gives the
top speed and leaves about 1.9 GB of VRAM free for long chats. 27 is equally fast but on the edge.

To re-tune later (after a llama.cpp update, or with a different context size), stop the server and run:
```bash
bash tune.sh 32 30 28 26
```
Then put the best number into `N_CPU_MOE="${N_CPU_MOE:-30}"` in `run-server.sh`.

**More context.** For long documents, use for example `CTX=65536 ./run-server.sh`. Only 10 of the 40 layers use full attention,
so long context is cheap on this model. If VRAM gets close to 12 GB and it suddenly slows down, use `N_CPU_MOE=32`.

## Using it with opencode (coding agent)

Set up and tested on 12 Dec 2026 with opencode v2.0.30. The config is at `~/.config/opencode/opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "llamacpp": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "llama.cpp (local)",
      "options": { "baseURL": "http://127.0.0.1:8080/v1", "apiKey": "local", "timeout": false },
      "models": {
        "qwen4-35b-a3b": {
          "name": "Qwen4 35B A3B Uncensored (local)",
          "tool_call": true,
          "reasoning": true,
          "limit": { "context": 65536, "output": 8192 }
        }
      }
    }
  },
  "model": "llamacpp/qwen4-35b-a3b",
  "share": "disabled"
}
```

**To use it:**
1. Terminal 1: `cd ~/open-weight && ./run-server.sh` (leave it running)
2. Terminal 2: `cd ~/your-project && opencode`
3. It uses the local model automatically. If not, pick **Qwen4 35B A3B Uncensored (local)** in the model picker (`/models`).

**What to expect (measured):**
- **The first message after starting the server takes about 1 minute.** opencode sends about 5,500 tokens of instructions, and at first they're read at about 95 tok/s because the n-gram table is still being pulled from disk. The server then keeps them cached, so later messages and new sessions skip that step (the follow-up step in the test took 1 s).
- It writes at about 26–36 tok/s.
- Tool use works. In the test it used the **Read** tool on a file and answered correctly.

**Notes:**
- `limit.context` must match the server's context (`CTX`, default 65536 in `run-server.sh`). If you change one, change the other.
- `"provider"` is marked deprecated in opencode 2's schema, but it still works, and it's the only format there with a field for the server address. If a future opencode update rejects it, that's the place to look.
- After editing the config, run `opencode reload`.
- **Privacy:** `"share": "disabled"` means sessions can never be uploaded as share links. opencode keeps its own session history in `~/.local/share/opencode`. Manage it with `opencode session` or delete it there.
- One-shot use without the interactive screen: `opencode run "your request"`.

## Lead + worker: Gemini 4 Neon (Antigravity CLI) directing one opencode worker

**Idea:** Gemini 4 Neon is the **lead** (senior or controller). It plans, writes precise instructions, and reviews.
The **worker** is opencode running your local Qwen4. It does the hands-on work: editing files and running commands.
There is **only ever one worker at a time**.

```
 you ──► agy (lead: Gemini 4 Neon, cloud) ──run_worker──► opencode (worker: Qwen4, local GPU)
             plans · reviews · verifies        one task at a time      reads · edits · runs commands
```

Antigravity can't use outside agents as subagents directly, so the worker is exposed to it as an **MCP tool**.

| Piece | Where | What it does |
|---|---|---|
| Antigravity CLI `agy` v1.5.30 | `~/.local/bin/agy` | Installed with Google's official script (SHA-512 verified). Updates itself. |
| Worker tool (MCP server) | `~/open-weight/worker/opencode_worker_mcp.py` | Provides one tool, `run_worker(task, directory, worker_session_id?)`, which runs `opencode run --auto` in the project folder. A **file lock** makes extra calls wait their turn. Pure Python, no packages. |
| MCP registration | `~/.gemini/config/mcp_config.json` | Registers `opencode-worker`, with a 30-minute per-call timeout |
| Lead agent | `~/.gemini/config/agents/lead.md` | The lead's role and rules: plan → delegate → review → report, never edit code itself, never run workers in parallel, give up on a task after 3 failed attempts |
| Launcher | `~/open-weight/lead.sh` | Starts the model server if needed, then `agy --agent lead --model gemini-4-neon-high`, allowing `run_worker` without a prompt each time (for that session only) |
| Worker log | `~/open-weight/worker/worker.log` | START/END line per task (time, folder, task, exit code, duration) |

**Tested (12 Dec 2026):**
- *Worker alone:* fixed a real bug (read → edit → ran the check → correct output) in 22 s. Two tasks sent at the same moment ran one after the other: the second waited 3 s and they never overlapped.
- *Full lead → worker run:* the request was "add `is_palindrome()` plus unit tests for both functions, and make sure they pass". It finished in **2 min 7 s**:
  1. Gemini made a 2-task plan.
  2. Worker: added the function (34 s). Gemini checked it with its own assertions.
  3. Worker: wrote 11 tests (27 s). Gemini reviewed them and spotted a missing final newline.
  4. Worker: fixed it in the **same session** (16 s).
  5. Gemini ran the suite (11 passed) and reported back.

  The three worker calls never overlapped, and every file change came from the worker.

### One-time: sign in to Antigravity

Gemini 4 Neon needs a **paid Google AI Pro or Ultra** plan, or a Gemini API key.

```bash
agy login
```
If no browser opens (common in WSL), it prints a link. Open it in Windows, sign in, and paste the code it shows back into the terminal.
Then check that Neon is available: `agy models | grep -i neon`. It should list `gemini-4-neon-low/medium/high/xhigh` (✅ done on 12 Dec 2026).

*API key instead:* put `{ "modelProvider": "gemini" }` in `~/.gemini/antigravity-cli/settings.json` and `export GEMINI_API_KEY=...` in `~/.bashrc`.

### Using it

```bash
cd ~/your-project
~/open-weight/lead.sh                                   # interactive
~/open-weight/lead.sh -p "Add input validation to app.py and a test for it"   # one-shot
```

Options: `LEAD_EFFORT=xhigh ~/open-weight/lead.sh` for harder problems, or `LEAD_EFFORT=medium` for faster or cheaper runs.
### Watching the worker and what it is allowed to do

The model is uncensored, so the worker is watched and boxed in:

**Watch it live** in a second Fedora terminal while the lead runs:
```bash
tail -f ~/open-weight/worker/live.log
```
Every command, file read, edit (as a diff) and answer appears with a timestamp as it happens.

**Read it afterwards:** every task leaves a record in `~/open-weight/worker/tasks/<date>-<session>.md` with the task, duration, exit code, **exactly what changed** (git diff plus new files) and the full transcript. `worker/worker.log` keeps a one-line start/end summary per task.

**Sandbox** (`worker/sandbox.sh`, bubblewrap). The worker runs in a box where:
- only the project folder is writable; the system is read-only and its "home" is an empty throwaway folder;
- your SSH keys, GitHub token, Antigravity login, shell history, other projects, `~/open-weight` and the Windows drives (`/mnt/c`) are invisible;
- no environment variables are passed in (API keys in your shell, like `TYPE_SAFE_API_KEY`, are not visible);
- it can't see or signal your other programs, and it dies when the lead exits.

**Blocked actions** (`worker/opencode-config/opencode.json`, used only by the worker; your own opencode is unchanged): web fetch and web search, edits outside the project, and shell commands such as `curl`, `wget`, `ssh`, `scp`, `git push`, `git remote`, `pip install`, `npm install`, `npx`, `sudo`, `dd`, `mkfs`. Edit that file to loosen or tighten the rules.

**Folder rules:** the worker refuses your home folder itself, hidden folders (`~/.ssh`, `~/.config`...), `~/open-weight` (so it can't change its own rules), and anything outside your home.

**Loop guard:** if the same error repeats 3 times, the task is stopped and the lead is told why (for example "split the task into smaller steps"). A task is also stopped after 25 minutes.

**Known limit:** the network is shared (the worker must reach the model on `127.0.0.1:8080`). The rules block the usual network commands, but a script the worker writes and runs (for example Python `urllib`) could still reach the internet. The live log and task record will show it if it happens.

**Other notes:**
- Use it on projects under git, so you can review and undo changes with `git diff` / `git checkout`.
- "The lead doesn't edit code" is enforced by the lead's instructions, not by a hard block.
- What the lead sees (your code and the worker's transcripts) goes to Google's cloud. What the worker does stays on your PC.
- A project `AGENTS.md` is read by the worker too. Instructions there that need the network or API keys (like the TypeSafe API) will now fail inside the sandbox.

## Settings the script uses

The sampling defaults (`--temp 0.7 --top-k 20 --top-p 0.9`) match the settings AtomicChat benchmarked with.
For long reasoning tasks, their model card suggests a more focused preset. Add it on the command line:

```bash
./run-server.sh --temp 0.35 --reasoning-effort high
```

Thinking (reasoning) is on by default. To turn it off for quick chat: `./run-server.sh --reasoning off`.

## Optional extras

- **Image input.** Download the projector into `models/`, then start with `--mmproj`:
  ```bash
  curl -L -o models/mmproj-Qwen4-35B-A3B-F16.gguf \
    https://huggingface.co/AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF/resolve/main/mmproj-Qwen4-35B-A3B-F16.gguf
  ./run-server.sh --mmproj models/mmproj-Qwen4-35B-A3B-F16.gguf
  ```
  It takes about 0.9 GB of extra VRAM, so you may need `N_CPU_MOE` 2–4 higher. The model card says vision quality with the uncensored edit is untested.
- **Without the LoRA.** Rename or delete `models/*Repair-LoRA.gguf`. The script only uses it if the file exists.
- **Smaller or bigger quant.** The same repo has AD-IQ4_XS (35.4 GB total; file 1 is 22.6 GB) if you want more headroom,
  or AD-Q5_K_M (43.7 GB) for slightly better quality, which is tight on RAM. Change the names in `download-model.sh` and `run-server.sh`.

## Optional speed-ups

- **Turn on EXPO in the BIOS.** Your RAM runs at the default 4800 MT/s. Generation speed is limited by RAM bandwidth,
  so EXPO can add about 10–25%. Four sticks on AM5 are sometimes unstable at high speeds, so if the PC crashes, go back to the default.
- **Close VRAM-heavy Windows apps** (games, browser tabs with heavy GPU use, overlays).

## Updating llama.cpp later

Qwen4 support is brand new, so updates may bring speed-ups and fixes:
```bash
cd ~/open-weight && bash build-llama.sh 2>&1 | tee build.log
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Permission denied` when running `./run-server.sh` or another script | The script lost its "executable" flag. This happens when it's edited from the Windows side. Run `chmod +x ~/open-weight/*.sh`. |
| `Context size has been exceeded` and the worker retries for a long time | The server must run with one slot (`-np 1`, already in `run-server.sh`); restart it. If it still happens, give the worker smaller tasks. |
| `unknown model architecture: 'qwen4exp'` | llama.cpp is too old. Rerun `build-llama.sh`. |
| Error about a missing split or shard | Both `-00001-` and `-00002-` files must be in `models/`, fully downloaded. Rerun `download-model.sh`. |
| Server killed while loading the model, with no error | WSL ran out of RAM. Make sure step 1 was applied (`free -g` shows about 23). If it still happens, switch to the smaller AD-IQ4_XS quant (file 1 is 22.6 GB). |
| `CUDA error: out of memory` | Raise `N_CPU_MOE` or lower `CTX`. |
| Slow, with lots of disk activity | The n-gram table is being read from a slow disk. Keep `models/` on the Linux filesystem, not `/mnt/c` or `/mnt/d`. |
| `nvidia-smi` not found or no GPU inside Fedora | Update the NVIDIA driver **on Windows** (never install the NVIDIA driver inside WSL), then `wsl --shutdown`. |
| `no kernel image is available` | Rerun `build-llama.sh`, which targets `CMAKE_CUDA_ARCHITECTURES=120` (RTX 50-series). |
| `localhost:8080` won't open in the Windows browser | Start with `./run-server.sh --host 0.0.0.0`, run `hostname -I` in Fedora, and open `http://<that-ip>:8080`. |

## Reference: what the server command does

```
-m ...-00001-of-00002.gguf   open shard 1; llama.cpp loads shard 2 automatically
--lora ...Repair-LoRA.gguf   AtomicChat's v6 repair adapter (if the file exists)
--load-mode mmap             memory-map the files instead of copying them into RAM
--lazy-mode on               read the 14 GB n-gram table from disk on demand instead of keeping it in RAM
-ngl 99                      put all layers on the GPU...
--n-cpu-moe 30               ...except the MoE experts of the first 30 layers, which stay in RAM
-c 65536                     64k-token context (shared by up to 4 parallel requests)
-fa on                       flash attention (faster, less VRAM)
--cache-type-k/v q8_0        compress the context cache (saves VRAM, negligible quality loss)
-t 8                         8 CPU threads (one per physical core on the 7800X3D)
--jinja                      use the model's own chat template (needed for thinking and tool calls)
--temp/--top-k/--top-p       sampling settings matching AtomicChat's benchmarks
```
