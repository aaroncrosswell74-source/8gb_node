# 🚀 Synap MCP Interceptor & Gateway (8gb_node)

An advanced, lightweight proxy for AI LLM Bridges & Multi-Client Protocol (MCP) tool execution.

## Features
- **Auto-Routing**: Proxies chat completions to the LLM bridge.
- **MCP Tool Interceptor**: Intercepts `[MCP: tool_name {...}]` text blocks in model output, executes them against local/remote MCP HTTP endpoints, and formats results cleanly back to the client.
- **Render Deployment Ready**: Preconfigured with `render.yaml` for 1-click cloud deployment.
- **Robust Error Handling & CORS**: Full cross-origin support and health probes.

## Service Endpoints
- `POST /v1/chat/completions`: AI Chat Proxy with MCP tool execution.
- `GET /v1/models`: Returns available models.
- `GET /health`: Health probe check for Interceptor, Bridge, and MCP gateway.
