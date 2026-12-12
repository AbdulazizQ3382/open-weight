#!/usr/bin/env python3
"""
opencode-worker: a tiny MCP (stdio) server that lets a lead agent (Gemini 4 Neon in the
Antigravity CLI) hand coding tasks to ONE opencode worker running the local Qwen4 model.

- Exactly one worker runs at a time: a file lock serializes calls. A second call waits in line.
- Each task runs `opencode run` inside the given project folder, with tools auto-approved,
  so the worker can actually read, edit and run things there.
- The tool returns the worker's transcript plus a session id. Pass that id back to send
  follow-up instructions to the same worker conversation (e.g. "fix the failing test").

Visibility and safety:
- Sandbox: opencode runs inside worker/sandbox.sh (bubblewrap). It sees only the project folder;
  your SSH key, GitHub token, logins, other projects and Windows drives are hidden.
- Rules: the worker uses its own opencode config (worker/opencode-config/) that denies web access,
  network commands (curl, wget, ssh, git push, pip/npm install...), sudo, and edits outside the project.
- Live view: every line the worker prints is appended, timestamped, to worker/live.log
  (watch with: tail -f ~/open-weight/worker/live.log).
- Records: one Markdown file per task in worker/tasks/ with the task, full transcript and the
  exact file changes (git diff, or a list of changed files outside git).

No third-party packages: plain JSON-RPC over stdin/stdout (MCP stdio transport).
"""
import fcntl
import json
import os
import re
import select
import subprocess
import sys
import time
import urllib.request
import uuid

HOME = os.path.expanduser("~")
REPO_DIR = os.path.join(HOME, "open-weight")
STATE_DIR = os.path.join(REPO_DIR, "worker")
LOCK_PATH = os.path.join(STATE_DIR, ".worker.lock")
LOG_PATH = os.path.join(STATE_DIR, "worker.log")
LIVE_PATH = os.path.join(STATE_DIR, "live.log")
TASKS_DIR = os.path.join(STATE_DIR, "tasks")
SANDBOX = os.path.join(STATE_DIR, "sandbox.sh")
LLAMA_HEALTH = os.environ.get("WORKER_LLAMA_HEALTH", "http://127.0.0.1:8080/health")
MODEL = os.environ.get("WORKER_MODEL", "llamacpp/qwen4-35b-a3b")
TASK_TIMEOUT = int(os.environ.get("WORKER_TIMEOUT_SECONDS", "1500"))
MAX_OUTPUT_CHARS = 12000
LOOP_ERROR_LIMIT = 3          # stop a task when the same error line appears this many times
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
OPENCODE = os.path.join(HOME, ".opencode", "bin", "opencode")

TOOL = {
    "name": "run_worker",
    "description": (
        "Delegate ONE concrete coding task to the opencode worker (a local Qwen4-35B-A3B model). "
        "The worker can read, create and edit files and run shell commands inside `directory`. "
        "Only one worker runs at a time; calls are queued. The worker is capable but weaker than you: "
        "give it small, specific, self-contained instructions (files, functions, expected behaviour, "
        "how to verify). Returns the worker's transcript and a `worker_session_id`; pass that id back "
        "in `worker_session_id` to give the same worker follow-up instructions with its context intact. "
        "Typical task time: 1-10 minutes."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Precise instructions for the worker."},
            "directory": {
                "type": "string",
                "description": "Absolute path of the project folder the worker should work in.",
            },
            "worker_session_id": {
                "type": "string",
                "description": "Optional. Continue an earlier worker conversation (from a previous result).",
            },
        },
        "required": ["task", "directory"],
    },
}


def log(msg):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def llama_up():
    try:
        with urllib.request.urlopen(LLAMA_HEALTH, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def check_directory(d):
    d = os.path.realpath(os.path.expanduser(d))
    if not os.path.isdir(d):
        return None, f"Directory does not exist: {d}"
    if d == HOME or not d.startswith(HOME + os.sep):
        return None, f"Refusing to run the worker outside a project folder under {HOME}: {d}"
    rel_parts = os.path.relpath(d, HOME).split(os.sep)
    if any(p.startswith(".") for p in rel_parts):
        return None, f"Refusing a hidden folder (it may hold credentials or app settings): {d}"
    if d == REPO_DIR or d.startswith(REPO_DIR + os.sep):
        return None, f"Refusing ~/open-weight itself: the worker must not be able to edit its own sandbox or rules."
    return d, None


def snapshot(directory):
    """Record the project's state before a task, so the task record can show exactly what changed."""
    if subprocess.run(["git", "-C", directory, "rev-parse", "--is-inside-work-tree"],
                      capture_output=True, text=True).returncode == 0:
        # `git stash create` captures tracked changes as a commit without touching the working tree.
        stash = subprocess.run(["git", "-C", directory, "stash", "create"], capture_output=True, text=True).stdout.strip()
        base = stash or subprocess.run(["git", "-C", directory, "rev-parse", "HEAD"],
                                       capture_output=True, text=True).stdout.strip()
        untracked = set(subprocess.run(["git", "-C", directory, "ls-files", "--others", "--exclude-standard"],
                                       capture_output=True, text=True).stdout.split("\n"))
        return {"git": True, "base": base, "untracked": untracked}
    return {"git": False, "time": time.time()}


def changes_since(directory, snap):
    if snap["git"]:
        diff = subprocess.run(["git", "-C", directory, "diff", snap["base"]] if snap["base"] else
                              ["git", "-C", directory, "diff"], capture_output=True, text=True).stdout
        now_untracked = set(subprocess.run(["git", "-C", directory, "ls-files", "--others", "--exclude-standard"],
                                           capture_output=True, text=True).stdout.split("\n"))
        new_files = sorted(f for f in now_untracked - snap["untracked"] if f)
        parts = []
        if new_files:
            parts.append("New files:\n" + "\n".join("  + " + f for f in new_files))
        parts.append("```diff\n" + (diff.strip() or "(no changes to tracked files)") + "\n```")
        return "\n\n".join(parts)
    changed = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", "__pycache__", ".venv")]
        for f in files:
            p = os.path.join(root, f)
            try:
                if os.path.getmtime(p) >= snap["time"]:
                    changed.append(os.path.relpath(p, directory))
            except OSError:
                pass
    return ("Not a git repository, so no diff. Files created or modified during the task:\n"
            + ("\n".join("  * " + c for c in sorted(changed)) or "  (none)"))


def run_sandboxed(cmd, directory, live, transcript):
    """Run cmd in the sandbox; stream every output line to the live log as it arrives."""
    p = subprocess.Popen([SANDBOX, directory] + cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, text=True, bufsize=1)
    deadline = time.time() + TASK_TIMEOUT
    error_counts = {}
    while True:
        if time.time() > deadline:
            p.kill()
            transcript.append(f"[worker stopped: exceeded {TASK_TIMEOUT}s]")
            live.write(time.strftime("%H:%M:%S ") + transcript[-1] + "\n"); live.flush()
            return -1
        ready, _, _ = select.select([p.stdout], [], [], 1.0)
        if ready:
            line = p.stdout.readline()
            if line == "":
                break
            line = ANSI.sub("", line.rstrip("\n"))
            transcript.append(line)
            if line.strip():
                live.write(time.strftime("%H:%M:%S ") + line + "\n"); live.flush()
            # Loop guard: the same error over and over means the worker is stuck retrying.
            if re.search(r"error|exceeded|failed", line, re.I):
                key = re.sub(r"\d+", "#", line.strip())[:200]
                error_counts[key] = error_counts.get(key, 0) + 1
                if error_counts[key] >= LOOP_ERROR_LIMIT:
                    p.kill()
                    hint = ""
                    if "context size" in line.lower():
                        hint = (" The model ran out of context: split the task into smaller steps "
                                "(fewer files per task, no large reads), or start a new worker session.")
                    transcript.append(f"[worker stopped: the same error repeated {LOOP_ERROR_LIMIT} times: "
                                      f"{line.strip()[:200]}]{hint}")
                    live.write(time.strftime("%H:%M:%S ") + transcript[-1] + "\n"); live.flush()
                    p.wait()
                    return -2
        elif p.poll() is not None:
            break
    return p.wait()


def run_worker(args):
    task = (args.get("task") or "").strip()
    if not task:
        return "Error: empty task.", True
    directory, err = check_directory(args.get("directory") or "")
    if err:
        return err, True
    if not llama_up():
        return ("Error: the local model server is not running (llama-server on 127.0.0.1:8080). "
                "Ask the user to start it: cd ~/open-weight && ./run-server.sh"), True

    session = (args.get("worker_session_id") or "").strip() or f"ses_worker_{uuid.uuid4().hex[:20]}"
    if not re.fullmatch(r"[A-Za-z0-9_\-]{6,80}", session):
        return f"Error: invalid worker_session_id: {session}", True

    os.makedirs(TASKS_DIR, exist_ok=True)
    waited = time.time()
    with open(LOCK_PATH, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)           # one worker at a time; others wait here
        waited = time.time() - waited
        log(f"START session={session} dir={directory} waited={waited:.0f}s task={task[:200]!r}")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        record_path = os.path.join(TASKS_DIR, f"{stamp}-{session}.md")
        snap = snapshot(directory)
        # --standalone: run opencode's server INSIDE the sandbox (not the shared background service).
        cmd = [OPENCODE, "run", "--standalone", "--auto", "-m", MODEL, "-s", session,
               "--title", "worker: " + task[:60].replace("\n", " "), task]
        transcript = []
        start = time.time()
        with open(LIVE_PATH, "a") as live:
            live.write(f"\n{'=' * 70}\n{time.strftime('%Y-%m-%d %H:%M:%S')}  TASK START  session={session}\n"
                       f"folder: {directory}\ntask: {task}\n{'-' * 70}\n"); live.flush()
            code = run_sandboxed(cmd, directory, live, transcript)
            elapsed = time.time() - start
            live.write(f"{'-' * 70}\n{time.strftime('%Y-%m-%d %H:%M:%S')}  TASK END  exit={code}  "
                       f"{elapsed:.0f}s  record: {record_path}\n"); live.flush()
        changes = changes_since(directory, snap)
        with open(record_path, "w") as rec:
            rec.write(f"# Worker task {stamp}\n\n| | |\n|---|---|\n| Session | `{session}` |\n"
                      f"| Folder | `{directory}` |\n| Exit code | {code} |\n| Duration | {elapsed:.0f} s |\n"
                      f"| Waited in queue | {waited:.0f} s |\n\n## Task\n\n{task}\n\n"
                      f"## Changes\n\n{changes}\n\n## Full transcript\n\n```\n" + "\n".join(transcript) + "\n```\n")
        log(f"END   session={session} exit={code} elapsed={elapsed:.0f}s record={os.path.basename(record_path)}")

    out = "\n".join(transcript).strip()
    if len(out) > MAX_OUTPUT_CHARS:
        out = "[...earlier output trimmed...]\n" + out[-MAX_OUTPUT_CHARS:]
    header = (f"worker_session_id: {session}\nexit_code: {code}\nelapsed_seconds: {elapsed:.0f}\n"
              f"queued_seconds: {waited:.0f}\ndirectory: {directory}\ntask_record: {record_path}\n"
              f"--- worker transcript ---\n")
    return header + (out or "(no output)"), code != 0


def reply(id_, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, id_ = req.get("method"), req.get("id")
        if id_ is None:                              # notification (e.g. notifications/initialized)
            continue
        if method == "initialize":
            pv = (req.get("params") or {}).get("protocolVersion", "2025-06-18")
            reply(id_, {"protocolVersion": pv,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "opencode-worker", "version": "1.0.0"}})
        elif method == "ping":
            reply(id_, {})
        elif method == "tools/list":
            reply(id_, {"tools": [TOOL]})
        elif method == "tools/call":
            params = req.get("params") or {}
            if params.get("name") != "run_worker":
                reply(id_, error={"code": -32602, "message": f"Unknown tool: {params.get('name')}"})
                continue
            try:
                text, is_err = run_worker(params.get("arguments") or {})
            except Exception as e:                   # never crash the server
                text, is_err = f"Worker error: {e!r}", True
            reply(id_, {"content": [{"type": "text", "text": text}], "isError": is_err})
        else:
            reply(id_, error={"code": -32601, "message": f"Method not found: {method}"})


if __name__ == "__main__":
    main()
