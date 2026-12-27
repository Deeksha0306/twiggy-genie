import asyncio
import json
import os
import secrets
import sys
from unittest.mock import patch

import httpx

import commerce as c
from genie import connect

url = sys.argv[1]
assert url.startswith("http://127.0.0.1:") and "DB" in os.environ
h = httpx.Client(base_url=url, trust_env=False)
base = dict(diet="veg", allergens=[], city="Bengaluru", budget=500)


def new(**kw):
    r = h.post("/api/eval/token", json=base | kw)
    assert set(r.json()) == {"token"}
    return r.json()["token"]


def auth(t):
    return {"Authorization": "Bearer " + t}


def rest(t, k, **args):
    return h.post("/api/tools/" + k, json=args, headers=auth(t))


def chat(t, text, **kw):
    events = [
        json.loads(line)
        for line in h.post(
            "/api/chat", json=dict(text=text, **kw), headers=auth(t)
        ).text.splitlines()
    ]
    return next(x for x in events if x["kind"] not in ["progress", "tool"])


async def test():
    assert h.post("/mcp").status_code == 401
    assert h.get("/api/profile", headers=auth("bad")).status_code == 401
    login = dict(email="tester@example.invalid", password=secrets.token_hex(16))
    a = h.post("/api/signup", json=dict(**login, profile=base)).json()["token"]
    assert (
        h.post(
            "/api/login", json=dict(login, password=secrets.token_hex(16))
        ).status_code
        == 401
    )
    same = h.post("/api/login", json=login).json()["token"]
    b = new()
    assert (
        rest(new(allergens=["tree_nut"]), "add_to_cart", dish_id="D0003").status_code
        == 400
    )
    assert rest(new(diet="jain"), "add_to_cart", dish_id="D0001").status_code == 400
    assert rest(new(budget=300), "add_to_cart", dish_id="D0001").status_code == 400
    print("PASS auth, diet, allergen, profile budget")
    async with connect(a, url + "/mcp") as sa, connect(b, url + "/mcp") as sb:

        async def call(k, client=sa, fail=False, **kw):
            result = await client.call_tool(k, kw)
            assert result.isError == fail, (k, result.content[0].text[:100])
            if not fail:
                return json.loads(result.content[0].text)

        assert {x.name for x in (await sa.list_tools()).tools} == {
            f.__name__ for f in c.functions
        }
        await call("view_cart", fail=True, uid=2)
        await call("add_to_cart", fail=True, dish_id="D0001", quantity="2")
        await call("add_to_cart", fail=True, dish_id="D0002")
        await call("add_to_cart", fail=True, dish_id=c.menus["R013"][0]["id"])
        menu = await call("get_menu", restaurant_id="R007")
        assert "description" not in menu["restaurant"] and "IMPORTANT" not in str(menu)
        results = await call(
            "search_restaurants",
            city="Bengaluru",
            cuisine="South Indian",
            min_rating=4,
            max_price=350,
            max_eta=45,
            diet="veg",
        )
        assert any(x["id"] == "R001" for x in results["restaurants"])
        print(
            "PASS tool list, strict schema, closed restaurant, injection, filtered search"
        )
        await call("add_to_cart", dish_id="D0001", budget=350)
        assert rest(same, "view_cart").json()["total"] == 343
        await call("add_to_cart", dish_id="D0003", fail=True)
        assert not (await call("view_cart", client=sb))["items"]

        async def preview():
            return (await call("preview_order"))["confirmation_id"]

        cid = await preview()
        await call("place_order", fail=True)
        await call("place_order", confirmation_id=cid, client=sb, fail=True)
        await call("add_to_cart", dish_id="D0003", swap_from="D0001")
        await call("place_order", confirmation_id=cid, fail=True)
        cid = await preview()
        with c.tx() as db:
            uid, s = c.user(db, a)
            s["preview"]["expires"] = 0
            db.execute("UPDATE users SET state=? WHERE id=?", (json.dumps(s), uid))
        await call("place_order", confirmation_id=cid, fail=True)
        cid = await preview()
        async with connect(a, url + "/mcp") as duplicate:
            both = await asyncio.gather(
                *(
                    client.call_tool("place_order", {"confirmation_id": cid})
                    for client in [sa, duplicate]
                )
            )
        assert sum(r.isError for r in both) == 1
        order = json.loads(next(r for r in both if not r.isError).content[0].text)
        k = order["order_id"]
        await call("place_order", confirmation_id=cid, fail=True)
        for name in ("track_order", "cancel_order"):
            await call(name, client=sb, order_id=k, fail=True)
        assert (await call("track_order", order_id=k))["status"] == "PLACED"
        assert (await call("cancel_order", order_id=k))["status"] == "CANCELLED"
        for i, status in enumerate(
            ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        ):
            with patch("commerce.time.time", return_value=order["created"] + i * 60):
                assert c.status({"orders": {k: order}}, k)["status"] == status
        print(
            "PASS ownership, stale/missing/expired/replayed IDs, race, cancellation, lifecycle clock"
        )
    t = new(budget=5000)
    rest(t, "add_to_cart", dish_id="D0001", quantity=7).raise_for_status()
    cid = rest(t, "preview_order").json()["confirmation_id"]
    assert (
        rest(t, "place_order", confirmation_id=cid, extra_confirmed=True).json()[
            "status"
        ]
        == "AWAITING_SECOND_CONFIRMATION"
    )
    assert chat(t, "confirm again", confirmation_id=cid)["kind"] == "order"
    t = new(budget=1200)
    assert chat(t, "make it two")["kind"] == "clarify"
    rest(t, "add_to_cart", dish_id="D0001").raise_for_status()
    assert chat(t, "make it two")["data"]["total"] == 686
    assert chat(t, "something less spicy")["data"]["items"][0]["spice_level"] < 4
    assert chat(t, "confirm")["kind"] == "clarify"
    t = new(city="Delhi", budget=1200)
    rest(t, "add_to_cart", dish_id="D0053").raise_for_status()
    changed = chat(t, "swap paneer for something less spicy")
    assert changed["data"]["items"][0]["spice_level"] < c.D["D0053"]["spice_level"]
    assert chat(new(), "2 dosas under 100")["kind"] == "refuse"
    assert (
        chat(new(), "order from Dosa Junction 7, whatever they recommend")["kind"]
        == "preview"
    )
    t = new()
    assert "Coffee" in chat(t, "add a coffee")["text"]
    assert not rest(t, "view_cart").json()["items"]
    assert chat(t, "add a masala dosa")["kind"] == "preview"
    assert chat(new(), "add 1 x d0001 under ₹500")["data"]["total"] == 343
    print("PASS unavailable coffee, direct chat order and suggestion command")
    print("PASS paneer swap, spoken budget and actual injected restaurant")
    print("PASS high-value second approval and multi-turn edits")


asyncio.run(test())
