# Coding AI — Multi-language Prototype

This repository is a developer MVP for a Coding AI that can:
- Generate code using an LLM (OpenAI-compatible API).
- Run code safely inside language-specific Docker sandboxes (Python, Node, Go).
- Generate unit tests via the LLM.
- Perform automated code reviews via the LLM.
- Simple token-based auth for basic protection.

## Quick start (developer machine)
1. Install prerequisites:
   - Docker
   - Python 3.10+
   - `pip install flask requests`

2. Build executor images:
   ```bash
   cd executor/python
   docker build -t coding-ai-executor-python:latest .
   cd ../node
   docker build -t coding-ai-executor-node:latest .
   cd ../go
   docker build -t coding-ai-executor-go:latest .
   cd ../..
   ```

3. Export environment variables:
   ```bash
   export OPENAI_API_KEY="sk-..."
   export OPENAI_MODEL="gpt-4o-mini"
   export CODING_AI_TOKEN="your-secret-token"
   ```

4. Run the server:
   ```bash
   python server.py
   ```

5. Open `http://localhost:5000` and enter the token.

## Security notes
This is a prototype. Do NOT expose to the public internet without:
- Strong authentication and rate limiting
- Running the executor inside hardened VMs or unprivileged runtimes (gVisor, Firecracker)
- Strict seccomp/apparmor policies and read-only mounts
- Continuous monitoring and sanitized logging