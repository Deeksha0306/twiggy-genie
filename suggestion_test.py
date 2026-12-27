"""Offline contract checks only. No live Gemini request or token usage."""

import asyncio, os
from unittest.mock import AsyncMock, patch
import httpx
from genie import suggest


async def test():
    with (
        patch.dict(os.environ, {"GEMINI_API_KEY": "test-only"}),
        patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as post,
    ):
        for name, query, expected in [
            ("search_restaurants", "dosa", ("dosa", None)),
            ("place_order", "dosa", None),
            ("search_restaurants", "invented", None),
        ]:
            fn = {"name": name, "args": {"query": query}}
            post.return_value = httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.invalid"),
                json={"candidates": [{"content": {"parts": [{"functionCall": fn}]}}]},
            )
            assert await suggest("something crunchy", {"dosa"}, {}) == expected
        post.side_effect = httpx.ReadTimeout("offline")
        assert await suggest("food", {"dosa"}, {}) is False
    print("PASS stubbed Gemini contract and fallback")


asyncio.run(test())
