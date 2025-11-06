
# server.py
# Coding AI backend (MVP) — multi-language support (Python, Node, Go), test generation, code review, and simple token auth.
# WARNING: This is a developer prototype. Do NOT expose to untrusted public without additional sandboxing and hardening.
import os
import subprocess
import json
import uuid
import shutil
from flask import Flask, request, jsonify, send_from_directory, abort
import requests
import tempfile
from pathlib import Path
import time
from functools import wraps

app = Flask(__name__, static_folder='.')

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ADMIN_TOKEN = os.getenv("CODING_AI_TOKEN", "devtoken")  # simple token for auth in this prototype

# Simple token auth decorator
def require_token(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "")
        if token.startswith("Bearer "):
            token = token.split(" ", 1)[1]
        if token != ADMIN_TOKEN:
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return wrapper

# ---------- LLM call ----------
def call_llm(prompt, max_tokens=1200, temperature=0.2):
    if not OPENAI_API_KEY:
        return {"error": "OPENAI_API_KEY not set in environment."}
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful coding assistant. Provide code, tests, and clear explanations."},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": max_tokens,
        "temperature": temperature
    }
    resp = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return {"text": data["choices"][0]["message"]["content"]}

# ---------- Executor helper (runs code in language-specific docker images) ----------
LANG_CONFIG = {
    "python": {
        "image": "coding-ai-executor-python:latest",
        "filename": "main.py",
        "cmd": ["python", "/work/main.py"]
    },
    "node": {
        "image": "coding-ai-executor-node:latest",
        "filename": "main.js",
        "cmd": ["node", "/work/main.js"]
    },
    "go": {
        "image": "coding-ai-executor-go:latest",
        "filename": "main.go",
        "cmd": ["bash", "-lc", "go run /work/main.go"]
    }
}

def run_in_docker(language, code_text, timeout_secs=8):
    cfg = LANG_CONFIG.get(language)
    if not cfg:
        return {"error": f"Unsupported language: {language}"}
    tmpdir = Path(tempfile.mkdtemp(prefix="codeexec_"))
    try:
        script_path = tmpdir / cfg["filename"]
        script_path.write_text(code_text, encoding="utf-8")

        cname = "exec_" + uuid.uuid4().hex[:12]

        cmd = [
            "docker", "run", "--rm",
            "--name", cname,
            "--network", "none",
            "-m", "512m",
            "--cpus", "0.5",
            "-v", f"{tmpdir}:/work:ro",
            cfg["image"]
        ] + cfg["cmd"]

        start = time.time()
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_secs)
        duration = time.time() - start

        return {
            "stdout": proc.stdout.decode("utf-8", errors="replace"),
            "stderr": proc.stderr.decode("utf-8", errors="replace"),
            "returncode": proc.returncode,
            "duration": duration
        }
    except subprocess.TimeoutExpired:
        return {"stdout": "", "stderr": "Execution timed out.", "returncode": -1, "duration": timeout_secs}
    except FileNotFoundError as e:
        return {"stdout": "", "stderr": f"Docker not found: {e}", "returncode": -2, "duration": 0}
    finally:
        try:
            shutil.rmtree(tmpdir)
        except Exception:
            pass

# ---------- Simple static UI ----------
@app.route("/")
def index():
    return send_from_directory('.', 'index.html')

# ---------- Endpoints ----------
@app.route("/generate", methods=["POST"])
@require_token
def generate():
    body = request.json or {}
    prompt = body.get("prompt", "")
    if not prompt:
        return jsonify({"error": "No prompt provided"}), 400
    try:
        out = call_llm(prompt)
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/run", methods=["POST"])
@require_token
def run_code():
    body = request.json or {}
    code = body.get("code", "")
    language = body.get("language", "python")
    timeout = int(body.get("timeout", 8))
    if not code:
        return jsonify({"error": "No code provided"}), 400

    # Basic blacklisting for safety
    dangerous_tokens = ["__import__", "open(", "subprocess", "socket", "requests", "fork", "exec(", "eval("]
    for tok in dangerous_tokens:
        if tok in code:
            return jsonify({"error": f"Disallowed token in code: {tok}"}), 400

    result = run_in_docker(language, code, timeout)
    return jsonify(result)

@app.route("/generate-tests", methods=["POST"])
@require_token
def gen_tests():
    body = request.json or {}
    code = body.get("code", "")
    language = body.get("language", "python")
    if not code:
        return jsonify({"error": "No code provided"}), 400
    # Ask LLM to produce tests
    prompt = f"Given the following {language} code, generate a set of unit tests (and only the test file) that thoroughly test edge cases. Return only the test file content delimited by triple backticks.\n\nCode:\n```\n{code}\n```\n"
    try:
        out = call_llm(prompt, max_tokens=1000)
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/code-review", methods=["POST"])
@require_token
def code_review():
    body = request.json or {}
    code = body.get("code", "")
    language = body.get("language", "python")
    request_type = body.get("request", "improve")  # e.g., improve, security, optimize
    if not code:
        return jsonify({"error": "No code provided"}), 400
    prompt = f"Perform a {request_type} code review on the following {language} code. Provide: (1) a short summary of issues, (2) suggested fixes or improved code, and (3) a concise changelog. Return markdown only.\n\nCode:\n```\n{code}\n```\n"
    try:
        out = call_llm(prompt, max_tokens=1200)
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
