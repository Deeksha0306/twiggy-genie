import os, httpx, json
from contextlib import asynccontextmanager
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def connect(token, url=None):
    url = url or "http://127.0.0.1:" + os.getenv("PORT", "8000") + "/mcp"
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token}, trust_env=False
    ) as http:
        async with streamable_http_client(url, http_client=http) as (r, w, _):
            async with ClientSession(r, w) as session:
                await session.initialize()
                yield session


async def stream(*args):
    yield ""
