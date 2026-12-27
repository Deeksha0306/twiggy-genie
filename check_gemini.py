"""One real suggestion request using the same client and model as Genie."""

import asyncio, os
from dotenv import load_dotenv

load_dotenv(".env")
from genie import suggest, D, R

if not os.getenv("GEMINI_API_KEY", "").strip():
    raise SystemExit(
        "Missing GEMINI_API_KEY. Check .env in this folder (not .env.example or .env.txt)."
    )
print("Testing", os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite")
names = {d["name"].lower().split(" (")[0] for d in D.values()}
cuisines = {r["cuisine"].lower(): r["cuisine"] for r in R.values()}
answer = asyncio.run(suggest("Suggest masala dosa", names, cuisines))
if answer is False:
    raise SystemExit(
        "Request failed. 400/403: check key and access. 404: check model. 429: check quota. Otherwise check connection and server logs."
    )
if not answer:
    raise SystemExit("No valid suggestion. Check model name and function calling.")
print("Gemini returned a valid catalog suggestion:", answer)
