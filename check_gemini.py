"""Run in the project venv. One live Gemini suggestion; no secrets printed."""

import asyncio
import os
import re
from pathlib import Path
import httpx
from dotenv import dotenv_values, load_dotenv


def main():
    os.chdir(Path(__file__).resolve().parent)
    path = Path(".env")
    if not path.exists():
        print(
            "No .env here."
            + (
                " Rename .env.txt to .env."
                if Path(".env.txt").exists()
                else " Checking process environment."
            )
        )
    if path.exists() and path.read_bytes().startswith(
        (b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")
    ):
        raise SystemExit("In VS Code save .env as UTF-8 without BOM and restart.")
    values = dotenv_values(path)
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
        if name in os.environ and name in values and values[name] != os.environ[name]:
            print(
                "CONFLICT:",
                name,
                "overrides .env. In PowerShell run Remove-Item Env:"
                + name
                + " -ErrorAction SilentlyContinue then restart and retest.",
            )
    load_dotenv(path)
    key = os.getenv("GEMINI_API_KEY", "")
    if not key.strip():
        raise SystemExit("No active GEMINI_API_KEY. Check .env next to server.py.")
    if not key.isascii() or any(c.isspace() for c in key):
        raise SystemExit("Remove spaces or non-ASCII characters in the API key.")
    model = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    if not re.fullmatch(r"[A-Za-z0-9.-]+", model):
        raise SystemExit("Use a bare model ID without models/ in GEMINI_MODEL.")
    print("Key loaded. Testing the same function call as Genie.")
    if not Path("data/twiggy_genie_v1/dishes.json").exists():
        raise SystemExit("Run python seed.py first.")
    from genie import suggest, D, R

    original = httpx.AsyncClient.post

    async def inspect_response(client, *args, **kwargs):
        try:
            r = await original(client, *args, **kwargs)
        except httpx.RequestError as e:
            print(
                type(e).__name__,
                "Check connection, proxy or timeout. Genie uses direct HTTPS.",
            )
            raise
        print("Google HTTP", r.status_code)
        if not r.is_success:
            try:
                error = r.json().get("error", {})
            except ValueError:
                error = {}
            message = str(error.get("message", "")).replace(key, "[hidden]").lower()
            if (
                "api key not valid" in message
                or "api_key_invalid" in str(error).lower()
            ):
                print("Key rejected. Check the active project key in Google AI Studio.")
            elif "leaked" in message or "expired" in message:
                print("Replace the expired or blocked key in Google AI Studio.")
            else:
                print(
                    {
                        400: "Invalid request. Check model and tool schema.",
                        401: "Authentication failed.",
                        403: "Access denied. Check API restrictions and model permissions.",
                        404: "Model not found. Set GEMINI_MODEL to a supported function-calling model ID.",
                        429: "Quota or rate limit reached. Check AI Studio usage.",
                        503: "Service busy. Retry later.",
                    }.get(r.status_code, "Provider error.")
                )
        return r

    httpx.AsyncClient.post = inspect_response
    try:
        names = {d["name"].lower().split(" (")[0] for d in D.values()}
        cuisines = {r["cuisine"].lower(): r["cuisine"] for r in R.values()}
        answer = asyncio.run(suggest("Suggest masala dosa", names, cuisines))
    finally:
        httpx.AsyncClient.post = original
    if answer is False:
        raise SystemExit("Suggestion failed. See diagnostic above.")
    if not answer:
        raise SystemExit(
            "No matching tool result. HTTP 200 means the request was accepted."
        )
    print(
        "PASS: Gemini returned a valid menu suggestion. Restart the app from this terminal."
    )


if __name__ == "__main__":
    main()
