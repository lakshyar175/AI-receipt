# AI Receipt v2 — multi-user Copilot prototype

A central application for authenticating an organisation's members, collecting supported AI usage metadata, producing receipts and offering optimisation recommendations in a local popup. **Not an AI gateway, browser extension or custom chatbot.** Copilot continues to communicate with its provider directly.

This is a rebuilt, deployable prototype based on the supplied AI Receipt / TraceRoost project. It is not yet production-certified, and the native Windows Copilot integration requires an acceptance test on the target version of VS Code.

## 1. Run locally (Windows)

1. Extract the ZIP into a **new folder**. Start Docker Desktop.
2. Double-click `Start-Server.bat`, or open PowerShell in this folder and run:

```powershell
docker compose up --build -d
```

3. Open **http://localhost:8000**. Select **New organisation**, enter a name, email and a password of at least 10 characters. This account becomes the organisation administrator.
4. In **Members**, create invitations for each team member using their email, department and team. Send each invitation link or code privately. Each person creates an account through **Join with invite**. No member needs to manually enter a user ID.
5. In **Configuration**, set verified per-million-token model prices, available model IDs, and optional monthly budget, currency conversion and environmental assumptions. Missing assumptions are reported as unknown, never guessed. Rates entered later affect new receipts; old receipts keep their original estimates.

### Test without Docker (single computer only)

```powershell
py -3.12 -m pip install -r backend/requirements-local.txt
cd backend
py -3.12 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

This uses SQLite in `backend/receipt.db` instead of PostgreSQL and does not require Redis. Use Docker for the intended PostgreSQL/pgvector + Redis deployment. Do not use the local SQLite database as a shared multi-user deployment. Python 3.12 or 3.13 is recommended.

## 2. Connect a member's laptop

A browser login alone cannot configure local VS Code files. Every laptop needs the small desktop companion once. The local companion uses Python/Tkinter; it does not require Docker, Node or a local copy of the backend.

1. Each member extracts the project locally, installs ordinary Python 3.12 with Tcl/Tk support if needed, and double-clicks **Start-Companion.bat**. Or run `python integration/companion.py`.
2. Enter the central server address (`http://localhost:8000` for a local test on the server computer; `https://your-domain` for remote members) and sign in with their own AI Receipt account.
3. Choose **Connect Copilot workspace**, select the folder normally opened in VS Code, and approve the configuration. The companion writes a dedicated `.github/hooks/ai-receipt.json` and backs up/update VS Code user settings. Do not commit this local hook file. Existing conflicting hook files are not overwritten. Review or remove the old AI Receipt hook from a previous version first; otherwise the installer refuses to replace it.
4. Keep the companion running. In VS Code, use **Developer: Reload Window** or fully restart if your version requires it. Use a trusted workspace and a Copilot agent session supporting hooks. Respect organisation-managed configuration; do not override corporate policy.
5. Enter a prompt in **normal GitHub Copilot Chat**, e.g. `Can you please explain binary search in Python`. A compression recommendation should be offered if the hook fires. Repeat the prompt to test exact fingerprint matching. The dashboard updates every four seconds when metadata arrives.

The companion detects known agent log directories/CLI executables and shows available log-import options. Sign-in identifies the device account; backend identity is derived from the authenticated token rather than client-supplied organisation labels. Logout/revoke disables ingestion. The companion currently needs to be running; it is not a packaged Windows service or installer, and workspace selection is a one-time explicit action per workspace. A member can sign in to the website separately to view their own dashboard.

### Copilot hook modes and what happens on acceptance

- **Default (current Copilot harness)**: `userPromptSubmitted` reads the original text and shows a popup when a finding is detected. Accept copies a suggested prompt or approved cached answer where applicable. It is advisory: it does not claim to cancel or rewrite the current request. The original request may proceed after the hook returns. Change the selected model in Copilot manually when recommended.
- **Modern transformed-prompt mode (experimental)**: opt into `userPromptTransformed`. If the runtime supplies the original prompt unchanged as `transformedPrompt`, an accepted compression or redaction returns `modifiedTransformedPrompt`. If context was added, it does not rewrite it. Actual application by the installed Copilot version is unverified. Do not treat this mode as a blocking or cache-replacement API.
- **Legacy Local harness**: only select this option if your VS Code session actually uses the legacy harness. On acceptance the hook returns its documented `decision: block` and the user can paste/resubmit the proposed text or switch models manually. The legacy harness is deprecated. Repeated tools can request denial via the supported pre-tool contract. Native effects must be verified on your machine.
- Decline or timeout: leave the original request unchanged. Backend or popup failure is fail-open. Hook timeout is configured as 60 seconds; popup auto-closes after 22 seconds (embedding model startup may take additional time). A decision is recorded as *requested* or *manual*, not as confirmed savings. A user cannot reliably hold every browser/desktop AI request via this integration.

The model field can be unavailable in a native prompt hook. To test model recommendations, enter the exact currently selected Copilot model ID in the companion and configure actual candidate IDs/rates in the dashboard. Do not represent this manual field as a confirmed provider model; telemetry model names are separately recorded for actual usage receipts.

## 3. If telemetry does not appear

- The local receiver listens on `http://127.0.0.1:4319`. Keep the companion signed in and running. Both `/v1/traces` and `/otel/v1/traces` are supported. Check that the app's Devices tab shows the session.
- Check VS Code User Settings for `github.copilot.chat.otel.enabled`, `github.copilot.chat.otel.exporterType` = `otlp-http`, `github.copilot.chat.otel.otlpEndpoint` = `http://127.0.0.1:4319`, and `github.copilot.chat.otel.captureContent` = `false`. The companion also attempts equivalent `chat.agentHost.otel.*` settings; support depends on the current version and policies. Inspect the actual settings accepted by your installation.
- For Agent Host versions using environment configuration, close all VS Code windows first. For a manual diagnostic only, launch VS Code with these PowerShell variables set (if your organisation permits it):

```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT = 'http://127.0.0.1:4319'
$env:OTEL_EXPORTER_OTLP_PROTOCOL = 'http/protobuf'
$env:OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT = 'false'
$env:COPILOT_OTEL_CAPTURE_CONTENT = 'false'
code .
```

- If logs are available, Copilot CLI, Claude Code, Codex and Cursor can be imported through the companion with permission. Cursor parser only reports tool actions where available; token counts may be absent. Gemini CLI and OpenCode discovery/OTel recognition exist but their local readers are not implemented. Do not collect OTel and local logs for the same session; cross-source deduplication is not guaranteed. Import may include older sessions; import only your own logs. The dashboard is calendar-month UTC.

References: https://code.visualstudio.com/docs/agent-customization/hooks , https://docs.github.com/en/copilot/reference/hooks-reference , https://code.visualstudio.com/docs/agents/reference/hooks-reference , https://code.visualstudio.com/docs/agents/guides/monitoring-agents

## 4. Semantic similarity and response cache

The default similarity test uses **hashed lexical word vectors**, not semantic AI embeddings. For true semantic similarity, install and download the local 384-dimensional MiniLM model once:

```powershell
py -3.12 -m pip install sentence-transformers
py -3.12 integration/download_embeddings.py
```

Use the same Python installation that launches the companion. Enable **Use downloaded semantic embedding model** in the companion and save preferences. When the model is available, the prompt is embedded locally, and the backend compares vectors in PostgreSQL pgvector (SQLite fallback uses a bounded cosine scan). A similarity score is a candidate signal, not proof of answer equivalence. The embedding model is not bundled and could not be downloaded in the test environment.

Enable **manually approved local response cache** and use **Cache an answer** to approve a non-sensitive, standalone stable computing question/answer. The answer is stored on that laptop for seven days with its prompt hash and optional semantic vector, scoped to that member and model. Raw prompts are not stored in this cache. Dynamic, private, time-sensitive and contextual requests are excluded by conservative rules; semantic matches require review. Cached answers are not automatically extracted from native Copilot chat or injected into it. If you choose reuse, you can copy the answer; avoid the model call only in a mode that allows you to cancel it or before sending manually. 

## 5. Deploy one shared instance for your team

On a cloud Linux VM with Docker Engine + Compose, e.g. AWS or Azure, upload/extract this folder. Provision a domain, point its DNS A/AAAA record at the VM, and allow inbound TCP 80/443 only (plus restricted SSH for administration). Do not publish PostgreSQL, Redis or port 8000 externally.

```bash
cp .env.example .env
# Edit .env: set a strong URL-safe POSTGRES_PASSWORD and your DOMAIN
# Do not use the example password for hosting.
docker compose -f compose.yaml -f compose.host.yaml up --build -d
```

The included Caddy service terminates HTTPS automatically when DNS and firewall prerequisites are met. The base app binds to loopback; Caddy accesses it over the Docker network. Verify `https://your-domain/api/health` and the login screen. Invite all members from the same central account and enter the same HTTPS server address in every laptop companion. A single central PostgreSQL instance aggregates their activity; do not start four independent local databases for a combined team report.

Before internet deployment, review access policy, email verification/password recovery (not implemented), rate limits, monitoring, database backup/restore, dependency updates, TLS, security testing, and retention. This is a prototype, not an externally audited SaaS. Compose and PostgreSQL/Redis deployment were not executable in the development environment; the SQLite backend was exercised. For backups, use `pg_dump` and a secured backup location; do not publish database dumps or bearer tokens. Avoid real confidential data until you have validated your policies.

## 6. Implementation status of the 26 requirements

| Requirement | Status in this version |
|---|---|
| Exact repetition | Implemented, scoped fingerprint detection; Redis accelerates exact lookups when available. |
| Semantic similarity | Optional MiniLM + pgvector; lexical fallback explicitly labelled. |
| Exact response cache | Opt-in approved local answer cache, not automatically harvested from Copilot. |
| Semantic response cache | Opt-in local semantic candidates; manual review and reuse. |
| Provider-side prompt cache | Reported cached token counts and configured cache-rate accounting; cannot force provider caching. |
| Cache freshness/context validation | Stable-concept allowlist, TTL and user review; cannot guarantee freshness. |
| Prompt compression/restructuring | Conservative local rules; copy/resubmit or experimental rewrite with user approval. |
| Complexity detection | Rule-based, not independently calibrated. |
| Cheaper model recommendation | Known model, configured rates and eligible task required. |
| Automatic model switching | Manual recommendation; native command-hook model switching not guaranteed. |
| Model escalation | Advisory for complex tasks; no autonomous escalation. |
| Context removal | Advice only; no unsafe deletion of conversation context. |
| History summarisation | Advice on compaction events; no automatic summary generation. |
| Attachment optimisation | Advice based on prompt cues; no attachment content access. |
| Agent loop detection | Same tool input/result hash signals. |
| Redundant tool prevention | User-approved denial request on supported pre-tool hook; not verified live. |
| Retry prevention | Repeated-failure warning; no automatic retry suppression. |
| Output length | Advisory, not forced. |
| Reasoning/execution budget | Advisory, not enforced. |
| Budget forecasting | Monthly run-rate when pricing coverage is complete. |
| Budget recommendations | Configured budget threshold signal. |
| Cross-user repetition | Optional exact fingerprint matching within one organisation; no response sharing. |
| Historical usage patterns | Current-month model/platform/team aggregates and recent receipt/decision history; advanced time-series analysis not included. |
| Personalised recommendations | Individual prompt history and complexity signals; advanced learned recommendations not included. |
| Carbon-aware recommendations | Comparison estimates from configured coefficients; no real-time grid/model-specific inference. |
| Redaction | Local heuristic detection and suggested redaction, not a complete DLP system. |

## 7. Privacy, billing, and architecture

- PBKDF2 password hashes, random hashed/revocable bearer tokens, 12-hour browser sessions and 30-day device sessions. Admin can see their organisation, members see only their own events. Invitation codes are one-use, email-bound, and expire after seven days. Browser token stored in session storage. Device token is in the user's local profile; protect that folder. All device events are authenticated, but the system cannot prove that the registered member was physically operating a shared laptop or that client-reported usage is genuine.
- The prompt hook analyses plaintext locally in memory and sends only metadata, fingerprints and vectors. Detected sensitive prompts omit the historical fingerprint/vector. Hashes/embeddings can still reveal information and are not encryption. Prompt fingerprint/vector entries expire after 30 days on that user's next analysis; event metadata retention requires operator policy. Opt-in responses are kept in local SQLite, not in the shared database. Local cache files are not encrypted by the app; use OS disk protection. Redaction rules are heuristic. Provider telemetry content capture is disabled by setup, but managed settings or environment variables can override it. The local forwarder relays the provider's OTLP payload; the server discards raw prompt, response and tool fields. Verify content capture is disabled before enabling telemetry. Do not deploy in a restricted environment until local telemetry sanitisation and policy are reviewed.
- Receipts record **reported** input/output/cached tokens, durations, tools and model calls. Token-based estimates are not actual Copilot subscription invoices, credits or payments. Unknown values remain unknown; configured cost/energy factors are illustrative unless verified by the operator. Comparison bills show potential prompt-input savings; they do not add overlapping offers or book accepted-but-unverified actions as realised savings. No provider usage is fabricated.
- Backend: FastAPI + SQLAlchemy, PostgreSQL/pgvector, Redis optional acceleration, OTLP JSON/protobuf parsing. Default frontend: dependency-free HTML/CSS/JS so the app does not depend on an npm build. Updated React source is included in `frontend/` for further development; it was syntax-checked but not built here because npm downloads were unavailable. The existing collector is replaced by a small authenticated local forwarding companion, not an inference gateway.

## 8. Test results

```powershell
py -3.12 -m pip install -r backend/requirements-local.txt httpx
py -3.12 -m unittest discover -s tests -v
```

**27 automated tests passed** in the development environment. They include test-only OTLP payloads, account registration, invitations, role/tenant isolation, authenticated ingestion, deduplication, billing and environmental arithmetic, local fingerprint/vector comparison, no raw prompt persistence, hook outputs via mocks, local cache scope/expiry and log parser tests. The browser smoke test (`tests/browser_smoke.py`) is provided separately; the test environment's browser administrator policy blocked navigation to localhost, so interactive browser validation was not completed. Docker/real PostgreSQL/Redis, optional MiniLM download, native VS Code hooks, Windows popup behavior and live Copilot telemetry remain to be checked on target machines.

## 9. Project files

- `backend/main.py`: API routes, permissions, device/telemetry ingestion and dashboards.
- `backend/store.py`, `security.py`: schema and authentication.
- `backend/optimisation.py`, `telemetry.py`, `telemetry_adapter.py`: recommendation and billing calculations.
- `backend/static/`: served frontend (no npm required).
- `frontend/`: optional React source.
- `integration/companion.py`, `hook.py`, `install_hooks.py`, `features.py`: laptop integration and popup.
- `integration/local_agents.py`, `local_cache.py`, `download_embeddings.py`: log readers, local response reuse, semantic model download.
- `compose.yaml`, `compose.host.yaml`, `Dockerfile`, `Caddyfile`: central deployment.
- `tests/`: reproducible automated tests.
- `TRACE_ROOST_LICENSE.txt`: retained attribution from supplied source.
