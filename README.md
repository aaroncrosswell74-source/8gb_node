# VibeTechX — Welcome Page + Interceptor (proof of concept)

Dec 11, 2026. Proof of concept only: welcome page on Netlify, interceptor
booting on Render. Not the full flow.

## Structure

```
welcome/            Welcome page only (static). Published by Netlify.
  index.html
interceptor/        MCP interceptor (Flask). Deployed on Render.
  interceptor.py
  requirements.txt
render.yaml         Render web service (gunicorn, --timeout 120, /health)
netlify.toml        Netlify publish = welcome/ only
requirements.txt    Same pins at repo root (fallback if rootDir is ignored)
```

## Interceptor

- Binds `0.0.0.0:$PORT` (11439 fallback for local runs).
- `GET /health` is public and returns booleans only — no endpoint URLs.
- Every `/v1/*` request requires `Authorization: Bearer <INTERCEPTOR_AUTH_TOKEN>`.
  Fail closed: token unset = `/v1/*` refused (503); wrong/missing token = 401.
- Outbound MCP calls send `Authorization: Bearer <MCP_API_KEY>` when set.
- Tool execution is fail-closed: set `MCP_TOOL_ALLOWLIST` (comma-separated)
  to name exactly which MCP actions may run. No allow-list + no local tool
  registry = denied.
- Log redaction for sensitive parameter keys is built in.
- No mesh addresses, keys, or tokens live in this repo. Everything is env.

### Render env vars (names only — values set in the Render dashboard)

`INTERCEPTOR_AUTH_TOKEN`, `BRIDGE_URL`, `MCP_URL`, `MCP_API_KEY`,
`MCP_TOOL_ALLOWLIST`

Known limitation, by design for this proof of concept: Render cannot reach
mesh-side bridge/MCP addresses. Until a reachable bridge exists (tailnet
join or a public endpoint — Matthew's call), `/health` answers and
authenticated `/v1/*` returns 502. Boot + auth + health is tonight's proof.

## Welcome page

Static page only. Netlify publishes `welcome/` and nothing else — no
intake, login, payment, or support flow in this proof of concept.

## Subdomain plan (TBD — Matthew to confirm names before attaching)

| Subdomain | Points at | Status |
|---|---|---|
| TBD (welcome) | Netlify site | Not attached |
| TBD (interceptor/API) | Render web service | Not attached |
| TBD (forum) | Existing forum host | Not attached |

No domains are invented here; names get filled in when Matthew calls them.

## Existing repo warning (checked Dec 11, 2026, read-only)

`vibetechxoffice-bit/WELCOME_PAGE` (private, default branch `main`) is NOT
empty: it already holds a full backend tree (app entrypoints, Stripe config,
SQL setup, `site/`, `templates/`, its own `render.yaml`, `netlify.toml`,
`requirements.txt`, `README.md`, and an env-named file). Pushing this
structure as-is would overwrite those four same-named root files. Decide
first: new branch, subfolder, or replace — Matthew's call. Nothing has been
pushed.
