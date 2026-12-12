#!/usr/bin/env python3
"""
opencode-worker: a tiny MCP (stdio) server that lets a lead agent (Gemini 4 Neon in the
Antigravity CLI) hand coding tasks to ONE opencode worker running the local Qwen4 model.

- Exactly one worker runs at a time: a file lock serializes calls. A second call waits in line.
- Each task runs `opencode run` inside the given project folder, with tools auto-approved,
  so the worker can actually read, edit and run things there.
- The tool returns the worker's transcript plus a session id. Pass that id back to send
  follow-up instructions to the same worker conversation (e.g. "fix the failing test").

No third-party packages: plain JSON-RPC over stdin/stdout (MCP stdio transport).
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid

HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(HOME, "open-weight", "worker")
LOCK_PATH = os.path.join(STATE_DIR, ".worker.lock")
LOG_PATH = os.path.join(STATE_DIR, "worker.log")
LLAMA_HEALTH = os.environ.get("WORKER_LLAMA_HEALTH", "http://127.0.0.1:8080/health")
MODEL = os.environ.get("WORKER_MODEL", "llamacpp/qwen4-35b-a3b")
TASK_TIMEOUT = int(os.environ.get("WORKER_TIMEOUT_SECONDS", "1500"))
MAX_OUTPUT_CHARS = 12000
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
    return d, None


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

    os.makedirs(STATE_DIR, exist_ok=True)
    waited = time.time()
    with open(LOCK_PATH, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)           # one worker at a time; others wait here
        waited = time.time() - waited
        log(f"START session={session} dir={directory} waited={waited:.0f}s task={task[:200]!r}")
        cmd = [OPENCODE, "run", "--auto", "-m", MODEL, "-s", session,
               "--title", "worker: " + task[:60].replace("\n", " "), task]
        start = time.time()
        try:
            p = subprocess.run(cmd, cwd=directory, capture_output=True, text=True,
                               timeout=TASK_TIMEOUT, stdin=subprocess.DEVNULL)
            out, code = (p.stdout or "") + (p.stderr or ""), p.returncode
        except subprocess.TimeoutExpired as e:
            out = ((e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
            out += f"\n[worker stopped: exceeded {TASK_TIMEOUT}s]"
            code = -1
        elapsed = time.time() - start
        log(f"END   session={session} exit={code} elapsed={elapsed:.0f}s")

    out = ANSI.sub("", out).strip()
    if len(out) > MAX_OUTPUT_CHARS:
        out = "[...earlier output trimmed...]\n" + out[-MAX_OUTPUT_CHARS:]
    header = (f"worker_session_id: {session}\nexit_code: {code}\nelapsed_seconds: {elapsed:.0f}\n"
              f"queued_seconds: {waited:.0f}\ndirectory: {directory}\n--- worker transcript ---\n")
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
