# Release acceptance · 27 December 2026

Private review build. **Public submission readiness is blocked** until deployment, publication, external verification and owner review.

| Area | Local result | Evidence / remaining gap |
|---|---|---|
| M1 | PASS for tested paths | Signup, login, wrong password, isolated eval tokens and protected profile. Editable address and profile implemented. Profile editor not exhaustively browser tested. |
| M2 | PASS for tested paths | Seed, search, menu, cart, swap, cancellation and tracking. Lifecycle checked with a controlled clock. Persistence across a hosting restart untested. |
| M3 | PASS locally | Python ClientSession over HTTP listed eight tools. Missing, stale, expired, foreign and consumed quotes rejected. One concurrent placement won. Remote MCP untested. |
| M4 | PASS for supported flows | Browser demo to cancellation at 390 and 1280 px, chat clarification, quantity and paneer swap. Limited rule-based language coverage. No LLM benchmark. |
| M5 | PASS for regressions | Diet, tree nut, limits, closed kitchen, cross-user access, injected R007, extra approval and duplicate checkout. No guarantee outside supported inputs. |
| M6 | PASS run coverage, FAIL five tasks | 40 real inputs, 35 passed and 5 failed. See [rows](results.json) and [method](README.md). |
| Release | UNTESTED | No publication or external account actions authorized. No test of uptime through January. |

| Surface | Exact local URL | Public URL |
|---|---|---|
| App | http://127.0.0.1:8000/ | Pending |
| MCP | http://127.0.0.1:8000/mcp | Pending |
| Eval token | http://127.0.0.1:8000/api/eval/token | Pending |
| Health | http://127.0.0.1:8000/health | Pending |
| GitHub | See included Git bundle | Pending |

These URLs require a local server. Do not submit loopback links. [Deployment and external test steps](DEPLOY.md).

27 Dec retest passed at 390 and 1280 px with empty allergy selection, simulated location permission and denial, guest checkout and cancel. All local regressions passed. Optional Gemini suggestion calls tested with stubs only. 40-case rerun with model disabled recorded 118.8 ms average.
