"""Stub Gemini only. Calls the real SDK and a disposable server via verify.py."""

import asyncio, json, sys, os
from unittest.mock import patch
import httpx
from genie import connect, respond


async def main():
    url = sys.argv[1]
    p = dict(city="Bengaluru", diet="veg", budget=1200, allergens=[])
    token = httpx.post(url + "/api/eval/token", json=p, trust_env=False).json()["token"]
    async with connect(token, url + "/mcp") as session:

        async def turn(t, action, **args):
            trace = []

            async def model(client, url, **kw):
                assert "generativelanguage.googleapis.com" in url
                assert token not in str(kw["json"])
                return httpx.Response(
                    200,
                    request=httpx.Request("POST", url),
                    json={
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {"functionCall": dict(name=action, args=args)}
                                    ]
                                }
                            }
                        ]
                    },
                )

            with (
                patch.dict(os.environ, {"GEMINI_API_KEY": "offline"}),
                patch.object(httpx.AsyncClient, "post", model),
            ):
                lines = [
                    json.loads(x)
                    async for x in respond(t, None, p, session, trace, b"test")
                ]
            print(t, lines[-1]["kind"], [x["name"] for x in trace])
            return lines[-1]

        x = await turn("something crispy", "search_restaurants", dish="Masala Dosa")
        assert x["kind"] == "suggest"
        x = await turn("add it", "add_to_cart")
        assert x["kind"] == "preview" and "Dosa" in x["data"]["items"][0]["name"]
        x = await turn("double that please", "set_quantity", quantity=2)
        assert x["data"]["items"][0]["quantity"] == 2
        assert (await turn("do it now", "place_order"))["kind"] == "clarify"
        assert (await turn("what am I paying", "view_cart"))["data"]["items"][0][
            "quantity"
        ] == 2
        assert (await turn("show me the menu", "get_menu", dish="dosa"))[
            "kind"
        ] == "menu"
        assert (await turn("coffee", "add_to_cart", dish="dosa"))["kind"] == "refuse"


asyncio.run(main())
