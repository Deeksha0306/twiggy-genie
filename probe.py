import asyncio
import sys

import httpx

from genie import connect

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


async def go():
    t = httpx.post(
        url + "/api/eval/token",
        trust_env=False,
        json=dict(city="Bengaluru", diet="veg", allergens=[], budget=500),
    ).json()["token"]
    async with connect(t, url + "/mcp") as s:
        print([x.name for x in (await s.list_tools()).tools])
        for k, a in [
            ("add_to_cart", {"dish_id": "D0001"}),
            ("preview_order", {}),
            ("place_order", {}),
            ("view_cart", {"extra": 1}),
        ]:
            x = await s.call_tool(k, a)
            assert x.isError == (k in ("place_order", "view_cart")), k
            print(k, "OK")


asyncio.run(go())
