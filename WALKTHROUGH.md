# Review and demo guide · 15–20 minutes

**0–2 min.** Open the local demo in a fresh window. Explain that the payment and delivery are simulated. Show the selected city, diet and budget. Explain the distinction between an external AI assistant and Genie's built-in rule-based client.

**2–6 min.** Ask “make it two” with an empty cart. Show the question. Try “vegetarian lunch under 350” and read the trace. Compare the quoted quantities, address, expiry and amount against the cart. Edit quantity and show a budget error if it would exceed the cap. Use Review order to refresh, confirm once and cancel promptly. A failed tool cannot produce a success receipt.

**6–9 min.** Open server.py at StrictMCP and Auth. Explain bearer ownership and strict validation. Run python probe.py against your running local instance. Explain that each token creates a separate identity. Show genie.py at connect and respond. The browser streams events while the SDK calls the same tools an assistant would use.

**9–13 min.** Open commerce.py at snapshot, preview_order and place_order. Explain why a frontend button alone would allow bypasses. Two requests can carry the same quote. BEGIN IMMEDIATE makes one wait until the other clears the quote. Show the regression that races them. The first high-value request records a pending decision. Even an early extra flag cannot skip that stage. Mention that a third-party client still controls its human interaction.

**13–16 min.** Show the dataset README, R007 and the stripped description in get_menu. Show results.json. Explain why 35 successes include some safe refusals. Mention the failed text-only MCP response decoder and the remaining no-match failures. Explain that timing includes verification requests. No paid model was used.

**16–18 min.** Disclose the scope of AI assistance in README.md. Describe only code you have actually reviewed. Explain one change you would make, such as storing order lines separately and locking individual carts, or adding a constrained model planner while preserving backend validation.

## Before presenting

- Run python verify.py. Read regression.py and explain the foreign-ID, expiry and double-click assertions without notes.
- For an exact swap demo use a Delhi vegetarian profile with ₹1,200, add D0053 through MCP for that account and ask “swap paneer for something less spicy”. The automated test covers this sequence.
- Try a small change you understand, rerun the checks and record what you personally changed. Review summary, release status and links. Keep tokens and personal information off screen.
