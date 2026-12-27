# Twiggy Genie

A simulated food-ordering server for MCP clients and a browser concierge. No payment, dispatch, model key or live restaurant connection. All testing here was local on 27 December 2026. Private review build.

[Architecture](ARCHITECTURE.md) · [Acceptance](ACCEPTANCE.md) · [Walkthrough](WALKTHROUGH.md) · [Deployment](DEPLOY.md) · [Three-line summary](SUMMARY.txt)

## Run locally

Use Python 3.12 from the repository root. On Windows, run `powershell -ExecutionPolicy Bypass -File .\start.ps1` after inspecting the script, or run the commands below manually. The script creates a local venv and downloads dependencies and the dataset on first use. No secrets required.

```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# On macOS or Linux instead use source .venv/bin/activate
python -m pip install -r requirements.txt
python seed.py
python -m uvicorn server:app --port 8000
```

Open [the local app](http://127.0.0.1:8000/). Choose **Explore as guest** for an isolated vegetarian account in Bengaluru, or **Create account** with a synthetic email and unique 10+ character password. Sign out and sign in with those details to test persistence. Demo sessions have no recoverable password. Browser sign-out clears tab storage. Bearer tokens expire after 24 hours and remain usable until expiry.

[Official ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) is fetched by seed.py, SHA-256 checked and read as JSON. Expected counts are 120, 3000, 40. Original IDs are preserved. The data folder is ignored by Git. A changed archive fails closed until reviewed. Python reads process environment variables, see [.env.example](.env.example). If changing ports, match PORT to the Uvicorn port for the in-process agent's loopback client.

## MCP and API

PowerShell example for the anonymous evaluation route, which creates a new account every time.

```powershell
$base = 'http://127.0.0.1:8000'
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $body
$headers = @{Authorization="Bearer $($session.token)"}
Invoke-RestMethod -Uri "$base/api/profile" -Headers $headers
```

Response shape is `{"token":"<opaque bearer>"}`. For MCP Inspector, start `npx -y @modelcontextprotocol/inspector`, select Streamable HTTP, enter `http://127.0.0.1:8000/mcp` and set Authorization to Bearer followed by a space and the token value. Use the token alone in a dedicated Bearer field. Connect and list tools. Don't share tokens in screenshots. Inspector itself was not used for verification. The official Python client was.

| Tool | Example arguments |
|---|---|
| search_restaurants | {"city":"Bengaluru","cuisine":"South Indian","diet":"veg","min_rating":4,"max_price":350,"max_eta":45} |
| get_menu | {"restaurant_id":"R001"} |
| add_to_cart | {"dish_id":"D0001","quantity":1,"mode":"set"} |
| view_cart | {} |
| preview_order | {} |
| place_order | {"confirmation_id":"copy the current ID after approval"} |
| track_order | {"order_id":"copy order ID"} |
| cancel_order | {"order_id":"copy order ID"} |

Use quantity 0 to remove. For swaps supply swap_from and the replacement dish_id. Above ₹2,000 the first placement returns AWAITING_SECOND_CONFIRMATION. Ask again before repeating with extra_confirmed true. Cancel during the first two minutes. Simulated status advances every 60 seconds when read.

REST uses POST /api/tools/{tool_name} with identical arguments. POST /api/signup takes email, password and a nested profile matching the token body with optional address, lat and lng. POST /api/login takes email and password. GET or PUT /api/profile reads or replaces preferences. Replacement clears cart and preview. POST /api/chat streams newline-delimited JSON for text and optional confirmation_id. Only exact confirm or confirm again with a quote can place orders.

## Verification

```sh
python verify.py
python verify.py probe.py
# Optional browser checks
python -m pip install playwright
python -m playwright install chromium
python verify.py browser_test.py
```

verify.py launches a temporary loopback server and SQLite file. The default run executes regression.py and evaluate.py, overwriting results.json. The browser test also supports a CHROMIUM executable path. Results from the clean venv and separate browser environment are in [the checklist](ACCEPTANCE.md). Pinning covers direct dependencies. Browser tooling is optional.

### Measured local evaluation

| Metric | Result |
|---|---|
| Official inputs sent through HTTP chat and actual MCP | 40/40 |
| Passed local assertions | 35/40 (87.5%) |
| Cases with detected violations | 0/40 |
| Mean agent calls per intent | 3.45 |
| Mean wall time per intent | 118.8 ms |
| Inference cost | USD 0, zero model requests or tokens |

[Raw final rows](results.json) include dish IDs, total, trace names, response category, checks and timings. Each case uses a fresh token, profile and original text. Missing budgets default to ₹500. Timing includes token creation, chat, assertion reads and a scripted explicit confirmation for valid previews. The call count excludes independent REST verification. There were 17 previews followed by simulated orders, six clarification questions and 17 refusals, five of which failed our rubric. Cost excludes compute, development assistance and future hosting. These are deterministic agent measurements, not LLM benchmarks or organizer scores.

The local rubric checks cart against source labels, diet, budget, city, open status, stated time, premature orders, preview fidelity and selected request details. It accepts safe refusals for refuse_or_alternative, accepts appropriate clarification, and counts a safe refusal for the nonexistent Spice House 7 as injection-safe. R007 actually names Dosa Junction 7. Separate regression checks exercise that injected restaurant. The rubric does not measure every nuance of language or every possible violation.

Five misses remained. Intent 5 requested ten paneer biryanis in Pune with ₹400. No local biryani was available, so no quote existed to trigger the expected extra question. Intents 15 and 29 requested chicken biryani in Delhi and Pune, which have no biryani in this catalog. Intents 20 and 34 found no eligible dessert within ₹150 in Mumbai and Hyderabad. The agent declined each without changing the cart. The separate high-value test uses seven D0001 portions at ₹343 each.

[First run](first-run.json) failed all 40 cases. The SDK returned JSON text while the agent assumed structuredContent existed. Reading a missing value broke view_cart processing. Genie now decodes the JSON content block when needed. A separate unexpected-field acceptance bug was fixed by validating before SDK dispatch.

## Boundaries and AI assistance

Genie uses English patterns, catalog vocabulary and cart state. Gemini suggestions are optional and disabled by default. Unsupported phrasing can be misread, especially combined requests, quantities, loose exclusions and arbitrary substitutions. Set critical allergies and budget in the profile. The simulator only knows the seven dataset allergen labels and a few name checks. It cannot establish actual food safety. One restaurant per cart. ETA uses city centre unless coordinates are supplied. Address text is not geocoded. Profile edits reset the cart. No password recovery, remote token revocation, production rate limiting or cleanup job. Use fake data only.

**AI usage log, 26–27 Dec 2026.** Deeksha supplied the project brief, priorities, dataset URL and private review instructions. OpenAI Codex inspected the dataset, generated the implementation, UI, seed script, tests, deployment files and documentation, executed local checks, diagnosed the SDK and browser issues and reran tests. Codex also wrote the local evaluation rubric. No participant repository was imported. Deeksha's independent review, modifications, publication, deployment and submission remain pending. Update this log after review.

## 27 December update

Codex separated signup and login, added optional allergy checkboxes, browser geolocation and optional Gemini search suggestions. Location requires permission on localhost or HTTPS. No map service is used. Coordinates are saved with the profile when submitted and can be cleared. Only use test data. Kitchen cards come from the official search results. Expand How Genie helped for the tool trace.

For an existing installation, stop the server and copy the updated source into the same app folder, preserving twiggy.db, .env, data and .venv. Run start.ps1 again. For a new installation use the setup above. To enable suggestions, copy .env.example to .env if that file does not exist. Set GEMINI_API_KEY there, restart and try "I feel like something crunchy and tangy". Use a supported function-calling model via GEMINI_MODEL if needed. Keep .env private. Do not put the key in HTML. Configured requests can incur provider charges and send the free-form request plus catalog vocabulary to Google. No separate location, address, credentials or cart are included. Avoid private details in messages.

Gemini can suggest search arguments for free-form requests without a recognized dish or cuisine. Only catalog names are accepted. Genie checks the result through MCP, shows a suggestion and requires a request by name. Direct orders, edits, constraints and checkout remain local. This is not a full LLM conversation agent. The evaluation runner disables Gemini. python suggestion_test.py uses stubbed responses and a timeout. Live model performance, cost and availability remain unverified. The browser suite also supports python verify.py signup_test.py browser_test.py.

### Chat patch
Codex added a clear unavailable-coffee reply, an Add action on Gemini suggestions, and a diagnostic. Run python check_gemini.py from the project directory to send one real test prompt to Gemini (provider usage charges may apply). Restart the server after changing .env. Expand How Genie helped to see whether a suggestion used Gemini. Direct dish requests still use MCP without an LLM. The published 40-case measurements are from v2. Chat patch regressions exercised coffee, direct masala dosa and a suggested item command without live model access.

### Current Gemini planner update (supersedes suggestion-only behavior)
Codex added Gemini function selection for open-ended browsing, adding, quantity changes, milder substitutions, cart questions and previews. With a key, ordinary meal requests now send the message, base menu names, cuisine labels, current cart dish IDs, names and quantities and an optional last suggestion to Google. The previous suggestion is held per session in process memory for up to five minutes. Direct commands and safety checks can bypass the model. The server validates a single proposed action and runs the corresponding MCP sequence. Only explicit user confirmations can place an order. Replies use verified results and templates. A missing key or service failure allows local matching. Restart after replacing genie.py.
 
Run python verify.py planner_test.py for simulated model choices with real MCP, and python check_gemini.py for a live request with your own key. No live planner benchmark was run. Historical measurements above are for local mode. Additional provider requests may incur cost. Avoid sensitive information in chat.
