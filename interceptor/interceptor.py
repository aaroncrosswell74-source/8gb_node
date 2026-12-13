#!/usr/bin/env python3
"""
MCP Interceptor - Advanced AI Gateway & Tool Protocol Proxy
Routes chat completion requests to the local/remote bridge, intercepts
text-based [MCP: tool_name {...}] blocks, executes them via the MCP gateway,
and injects system execution policies.
"""

import json
import logging
import os
import re
import sys
import requests
from pathlib import Path
from flask import Flask, request, Response

# Add parent directory to sys.path so synap_config can be imported if present
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import synap_config
    DEFAULT_BRIDGE = synap_config.url("studio")
    DEFAULT_MCP = synap_config.url("mcp_http")
except Exception:
    DEFAULT_BRIDGE = "http://127.0.0.1:11434"
    DEFAULT_MCP = "http://127.0.0.1:11438"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("Interceptor")

app = Flask(__name__)

# Configuration
BRIDGE_URL = (os.getenv("BRIDGE_URL") or DEFAULT_BRIDGE).rstrip("/")
MCP_URL = (os.getenv("MCP_URL") or DEFAULT_MCP).rstrip("/")
MCP_API_KEY = os.getenv("MCP_API_KEY", "")
ALLOWLIST_ENV = os.getenv("MCP_TOOL_ALLOWLIST", "")
TOOL_ALLOWLIST = set(ALLOWLIST_ENV.split(",")) if ALLOWLIST_ENV else None

SYSTEM_PROMPT = """EXECUTION POLICY & TOOL INSTRUCTIONS

You are connected to the Synap development bridge and MCP gateway.

EXECUTION RULES:
- For any task requiring system actions, file access, ADB, memory, or build operations, invoke the appropriate registered MCP tool immediately.
- Never fabricate tool execution or success. Use returned results as factual evidence.
- Keep responses concise. Avoid unnecessary preambles, play-by-play narration, or redundant explanations.
- Preserve existing files and uncommitted work.
- Never reset, clean, overwrite, commit, or push without explicit user authorization.
- If a tool fails, report the exact error and stop rather than guessing.
- Only invoke declared MCP tools. Do not invent tools.

TEXT-BASED MCP PROTOCOL FORMAT:
To invoke a tool, output EXACTLY:
[MCP: tool_name {"param": "value"}]

AVAILABLE MCP TOOLS:
- adb_devices: List connected Android devices. Params: {}
- adb_install: Install APK on device. Params: {"path": "<apk_path>"}
- adb_shell: Run shell command on Android device. Params: {"command": "<cmd>"}
- gradle_build: Build APK via Gradle. Params: {"task": "<task>"}
- git_commit: Commit changes to Git. Params: {"message": "<msg>"}
- git_push: Push changes to remote repository. Params: {}
- search_memory: Search stored memory context. Params: {"query": "<query>"}
- ingest_memory: Store information in long-term memory. Params: {"content": "<text>"}
- read_file: Read file content from filesystem. Params: {"file_path": "<abs_path>"}
- list_directory: List files and folders in directory. Params: {"directory_path": "<abs_path>"}

IMPORTANT: Emit the tool block [MCP: tool_name {...}] directly without wrapping in explanations when executing an action.
"""


def extract_balanced_json(text: str, start_pos: int):
    """Parses a balanced JSON object starting at start_pos '{'."""
    depth = 0
    in_string = False
    escape = False
    for i in range(start_pos, len(text)):
        char = text[i]
        if in_string:
            if escape:
                escape = False
            elif char == '\\':
                escape = True
            elif char == '"':
                in_string = False
        else:
            if char == '"':
                in_string = True
            elif char == '{':
                depth += 1
            elif char == '}':
                depth -= 1
                if depth == 0:
                    return text[start_pos:i+1], i+1
    return None, -1


def parse_mcp_blocks(text: str):
    """Find and yield (match_start, match_end, tool_name, params_dict, raw_params)."""
    pos = 0
    mcp_prefix = "[MCP:"
    while True:
        idx = text.find(mcp_prefix, pos)
        if idx == -1:
            break
        
        bracket_end = text.find("]", idx)
        if bracket_end == -1:
            pos = idx + len(mcp_prefix)
            continue

        inner = text[idx + len(mcp_prefix):bracket_end].strip()
        parts = inner.split(None, 1)
        if not parts:
            pos = bracket_end + 1
            continue

        tool_name = parts[0]
        params_raw = parts[1] if len(parts) > 1 else "{}"

        try:
            params = json.loads(params_raw)
        except Exception:
            json_start = inner.find("{")
            if json_start != -1:
                json_str, _ = extract_balanced_json(inner, json_start)
                if json_str:
                    try:
                        params = json.loads(json_str)
                    except Exception:
                        params = None
                else:
                    params = None
            else:
                params = None

        yield idx, bracket_end + 1, tool_name, params, params_raw
        pos = bracket_end + 1


def execute_mcp_blocks(text: str) -> str:
    """Execute all detected MCP blocks and replace with their structured output."""
    if "[MCP:" not in text:
        return text

    blocks = list(parse_mcp_blocks(text))
    if not blocks:
        return text

    result_pieces = []
    last_idx = 0

    headers = {"Content-Type": "application/json"}
    if MCP_API_KEY:
        headers["Authorization"] = f"Bearer {MCP_API_KEY}"

    for start_idx, end_idx, tool_name, params, raw_params in blocks:
        result_pieces.append(text[last_idx:start_idx])

        if TOOL_ALLOWLIST and tool_name not in TOOL_ALLOWLIST:
            logger.warning(f"⚠️ Tool '{tool_name}' blocked by allowlist.")
            result_pieces.append(f"\n[MCP: {tool_name} → ✗ Tool blocked by execution allowlist]\n")
            last_idx = end_idx
            continue

        if params is None:
            logger.warning(f"❌ Failed to parse JSON parameters for {tool_name}: {raw_params}")
            result_pieces.append(f"\n[MCP: {tool_name} → ✗ JSON parse error: Invalid parameter payload]\n")
            last_idx = end_idx
            continue

        logger.info(f"🔧 Executing MCP Tool: {tool_name} with params: {params}")

        try:
            resp = requests.post(
                f"{MCP_URL}/api/{tool_name}",
                json={"params": params},
                headers=headers,
                timeout=45
            )
            
            if resp.status_code == 200:
                res_data = resp.json()
                logger.info(f"✅ MCP Response for {tool_name}: {res_data}")

                if res_data.get("success", True):
                    output = res_data.get("result") or res_data.get("data") or res_data.get("body")
                    if output is None:
                        output = {k: v for k, v in res_data.items() if k not in ("success", "_ms", "id")}

                    if not output and len(res_data) > 0:
                        output = res_data

                    if isinstance(output, (dict, list)):
                        formatted_out = json.dumps(output, indent=2)
                    else:
                        formatted_out = str(output)

                    if len(formatted_out) > 3000:
                        formatted_out = formatted_out[:3000] + "\n... [truncated]"

                    result_pieces.append(f"\n```\n{formatted_out}\n```\n")
                else:
                    err_msg = res_data.get("error") or res_data.get("message") or "Unknown error"
                    result_pieces.append(f"\n[MCP: {tool_name} → ✗ {err_msg}]\n")
            else:
                result_pieces.append(f"\n[MCP: {tool_name} → ✗ HTTP {resp.status_code}: {resp.text[:200]}]\n")

        except Exception as e:
            logger.error(f"❌ Execution exception for {tool_name}: {e}")
            result_pieces.append(f"\n[MCP: {tool_name} → ✗ Connection failure: {str(e)}]\n")

        last_idx = end_idx

    result_pieces.append(text[last_idx:])
    return "".join(result_pieces)


@app.after_request
def add_cors_headers(response):
    """Inject CORS headers for web/render client integration."""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Requested-With"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return response


@app.route("/v1/<path:path>", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])
def proxy(path):
    """Proxy OpenAI-compatible requests to the LLM bridge and intercept tool execution."""
    if request.method == "OPTIONS":
        return Response(status=204)

    payload_data = None
    if request.method == "POST":
        try:
            payload_data = request.get_json(silent=True)
            if payload_data and isinstance(payload_data, dict):
                messages = payload_data.get("messages", [])
                if messages and isinstance(messages, list):
                    has_system = any(m.get("role") == "system" for m in messages)
                    if not has_system:
                        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
                        payload_data["messages"] = messages
        except Exception as err:
            logger.debug(f"JSON extraction error: {err}")

    url = f"{BRIDGE_URL}/v1/{path}"
    logger.info(f"➡️ Proxying {request.method} request to {url}")

    try:
        req_headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}

        if payload_data is not None:
            body = json.dumps(payload_data).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        else:
            body = request.get_data()

        resp = requests.request(
            method=request.method,
            url=url,
            headers=req_headers,
            data=body,
            stream=True,
            timeout=120
        )

        # Intercept tool calls in chat completion non-streamed responses
        if "chat/completions" in path and request.method == "POST":
            try:
                data = resp.json()
                choices = data.get("choices", [])
                if choices and isinstance(choices, list):
                    content = choices[0].get("message", {}).get("content", "")
                    if content:
                        modified_content = execute_mcp_blocks(content)
                        if modified_content != content:
                            data["choices"][0]["message"]["content"] = modified_content
                            return Response(
                                json.dumps(data),
                                status=resp.status_code,
                                content_type="application/json"
                            )
            except Exception as e:
                logger.debug(f"Non-JSON or streaming response in chat completions: {e}")

        # Stream response back to client
        def generate():
            for chunk in resp.iter_content(chunk_size=1024):
                if chunk:
                    yield chunk

        return Response(
            generate(),
            status=resp.status_code,
            content_type=resp.headers.get("content-type", "application/json")
        )

    except Exception as e:
        logger.error(f"❌ Proxy gateway error: {e}")
        return {"error": f"Bridge connection error: {str(e)}"}, 502


@app.route("/health")
def health():
    """Health check verifying bridge and MCP gateway connectivity."""
    bridge_ok = False
    mcp_ok = False
    
    try:
        r_b = requests.get(f"{BRIDGE_URL}/v1/models", timeout=5)
        bridge_ok = r_b.status_code == 200
    except Exception:
        pass

    try:
        r_m = requests.get(f"{MCP_URL}/health", timeout=5)
        mcp_ok = r_m.status_code == 200 or r_m.status_code == 404
    except Exception:
        pass

    return {
        "status": "ok",
        "interceptor": "online",
        "bridge": {"url": BRIDGE_URL, "status": "online" if bridge_ok else "unreachable"},
        "mcp": {"url": MCP_URL, "status": "online" if mcp_ok else "unreachable"}
    }


@app.route("/v1/models")
def models():
    """Forward model list from bridge."""
    try:
        resp = requests.get(f"{BRIDGE_URL}/v1/models", timeout=10)
        return Response(resp.content, status=resp.status_code, content_type="application/json")
    except Exception as e:
        return {"error": f"Failed to fetch models from bridge: {str(e)}"}, 502


if __name__ == "__main__":
    port = int(os.getenv("PORT", 11439))
    logger.info("=" * 60)
    logger.info("🚀 SYNAP MCP INTERCEPTOR & AI GATEWAY")
    logger.info(f"📡 LLM Bridge Target : {BRIDGE_URL}")
    logger.info(f"🔧 MCP Gateway Target: {MCP_URL}")
    logger.info(f"🌐 Listening on      : 0.0.0.0:{port}")
    logger.info("=" * 60)
    app.run(host="0.0.0.0", port=port, debug=False)
