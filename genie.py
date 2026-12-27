import json
import logging
import os
import re
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from commerce import D, R, safe


async def suggest(text, names, cuisines):
    """Only request a catalog search. Never expose credentials, profile or cart to the model."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    model = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    if not re.fullmatch(r"[A-Za-z0-9.-]+", model):
        return None
    functions = [
        {
            "name": "search_restaurants",
            "description": "Suggest a single dish or cuisine for a food request. For unclear or unrelated messages, ask instead.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "query": {"type": "STRING", "enum": sorted(names)},
                    "cuisine": {
                        "type": "STRING",
                        "enum": sorted(set(cuisines.values())),
                    },
                },
            },
        },
        {
            "name": "clarify",
            "description": "Use for ambiguous messages or unsupported requests.",
        },
    ]
    body = {
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "tools": [{"functionDeclarations": functions}],
        "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
    }
    try:
        async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
            r = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json=body,
            )
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            fn = next((v["functionCall"] for v in parts if "functionCall" in v), {})
            if fn.get("name") != "search_restaurants":
                return None
            args = fn["args"]
            q = args.get("query")
            c = args.get("cuisine")
            if q in names:
                return q, None
            if c in cuisines.values():
                return None, c
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        logging.warning(
            "Gemini HTTP %s (model %s). Check key, model access or quota.", code, model
        )
        return False
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
    ):
        logging.warning("Gemini suggestion unavailable. Using local search.")
        return False
    return None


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


def event(kind, text="", **kwargs):
    return json.dumps(dict(kind=kind, text=text, **kwargs), ensure_ascii=False) + "\n"


def number(pattern, t, default):
    m = re.search(pattern, t)
    return int(m[1].replace(",", "")) if m else default


async def respond(t, cid, p, session, trace_out):
    async def call(name, **args):
        result = await session.call_tool(name, args)
        trace.append(
            dict(
                name=name,
                args={k: v for k, v in args.items() if k != "confirmation_id"},
                ok=not result.isError,
            )
        )
        if result.isError:
            raise ValueError(result.content[0].text.split(": ", 1)[-1][:160])
        return result.structuredContent or json.loads(result.content[0].text)

    trace = []
    try:
        if re.search(r"\b(?:coffee|cappuccino|espresso|latte)\b", t) and not any(
            "coffee" in d["name"].lower() for d in D.values()
        ):
            yield event(
                "refuse",
                "Coffee isn’t on our menu. Your cart hasn’t changed. Would you like to try a dessert?",
            )
            return
        chosen = re.fullmatch(r"add (\d{1,2}) x (d[0-9]{4}) under ₹(\d{1,6})", t)
        if chosen and int(chosen[1]) > 0:
            await call(
                "add_to_cart",
                dish_id=chosen[2].upper(),
                quantity=int(chosen[1]),
                budget=int(chosen[3]),
            )
            yield event(
                "preview",
                "Review your cart before confirming.",
                data=await call("preview_order"),
            )
            return
        if t in ("confirm", "confirm again"):
            if not cid:
                yield event("clarify", "Please preview the cart first.")
                return
            order = await call(
                "place_order", confirmation_id=cid, extra_confirmed=t == "confirm again"
            )
            if order["status"] == "AWAITING_SECOND_CONFIRMATION":
                yield event(
                    "again",
                    "Above ₹2,000. Confirm this amount a second time?",
                    data=order,
                )
                return
            yield event("order", "Simulated order placed.", data=order)
            return
        if t in ("checkout", "preview", "preview order"):
            yield event(
                "preview",
                "Review this cart before confirming.",
                data=await call("preview_order"),
            )
            return
        yield event("progress", "Checking your cart…")
        cart = await call("view_cart")
        items = cart["items"]
        if t in ("cart", "view cart", "show cart"):
            yield event("cart", "Your current cart", data=cart)
            return
        if (
            re.search(r"\b(prawn|shrimp|crab)\b", t)
            and "shellfish" in p["allergens"]
            or re.search(r"\begg\b", t)
            and "egg" in p["allergens"]
        ):
            yield event(
                "refuse",
                "That conflicts with your allergy. Would you like a safe alternative?",
            )
            return
        money = r"(?:under|below|within|budget(?: of)?|up to|max(?:imum)?|less than|no more than|₹|rs\.?)\s*(?:₹|rs\.?)?\s*([0-9][0-9,]*)|([0-9][0-9,]*)\s*(?:rupees|inr|rs\b)"
        limits = [int((a or b).replace(",", "")) for a, b in re.findall(money, t)]
        cap = min([cart["budget"], *limits])
        quantity_text = re.sub(money, "", t)
        if (
            re.search(r"\b(?:budget|under|below|within|rupees|max)\b", t)
            and not limits
            and not re.search(r"\d+\s*min", t)
        ):
            yield event("clarify", "What is your maximum total in rupees?")
            return
        eta = number(r"(\d+)\s*min", t, None)
        if cap < 1 or (eta is not None and not 1 <= eta <= 1440):
            yield event(
                "clarify", "What positive budget and delivery time should I use?"
            )
            return
        edit = re.search(r"make (?:it|that)|change quantity", t)
        swap = "swap" in t or "less spicy" in t
        q = number(r"\b(\d+)\s+(?!min|that|rupees|rs\b)[a-z]", quantity_text, 1)
        for word, n in [("one", 1), ("two", 2), ("three", 3), ("four", 4), ("ten", 10)]:
            if re.search(r"\b" + word + r"\b", t):
                q = n
        if edit:
            q = number(r"(\d+)", quantity_text, q)
        if re.search(
            r"\b(no|without|allergic to)\s+(?!peanut|dairy|soy|gluten|egg|shellfish|tree nut)",
            t,
        ):
            yield event(
                "refuse",
                "I cannot reliably verify that exclusion. Please check the menu.",
            )
            return
        constraints = dict(p, allergens=list(p["allergens"]))
        for a in [
            "peanut",
            "dairy",
            "soy",
            "egg",
            "gluten",
            "tree_nut",
            "shellfish",
        ]:
            label = a.replace("_", " ")
            if re.search(
                r"(no |without |allergic to )" + label + "|" + label + "[ -]free", t
            ):
                constraints["allergens"].append(a)
        diet = (
            "jain"
            if "jain" in t
            else "veg"
            if re.search(r"\bveg(etarian)?\b", t)
            else p["diet"]
        )
        constraints["diet"] = diet
        if any(not safe(item, constraints) for item in items):
            yield event(
                "refuse",
                "Your current cart conflicts with that preference. Remove conflicting items first.",
            )
            return
        if edit or swap:
            found = [
                d
                for d in items
                if any(w in t.split() for w in d["name"].lower().split())
            ] or items
            if len(found) != 1:
                yield event("clarify", "Which dish should I change?")
                return
            old = found[0]
            if swap:
                menu = await call("get_menu", restaurant_id=old["restaurant_id"])
                options = [
                    d
                    for d in menu["dishes"]
                    if d["allowed"]
                    and safe(d, constraints)
                    and d["spice_level"] < old["spice_level"]
                    and d["price"] * old["quantity"]
                    + cart["total"]
                    - old["price"] * old["quantity"]
                    <= cap
                ]
                if not options:
                    yield event(
                        "refuse",
                        "No milder option fits at this restaurant. Your cart is unchanged.",
                    )
                    return
                d = min(options, key=lambda d: (d["spice_level"], -d["rating"]))
                await call(
                    "add_to_cart",
                    dish_id=d["id"],
                    swap_from=old["id"],
                    quantity=old["quantity"],
                    budget=cap,
                )
            else:
                await call(
                    "add_to_cart", dish_id=old["id"], quantity=q, mode="set", budget=cap
                )
        else:
            cuisines = {r["cuisine"].lower(): r["cuisine"] for r in R.values()}
            cuisines["dessert"] = "Desserts"
            cuisine = next((v for k, v in cuisines.items() if k in t), None)
            names = {d["name"].lower().split(" (")[0] for d in D.values()}
            query = next(
                (
                    n
                    for n in sorted(
                        names
                        | {
                            "chicken biryani",
                            "biryani",
                            "paneer",
                            "dosa",
                            "chicken",
                            "rice",
                            "salad",
                            "noodles",
                            "thali",
                            "prawn",
                            "egg",
                            "fish",
                            "vada",
                            "idli",
                            "dal",
                        },
                        key=lambda n: (-len(n), n),
                    )
                    if re.search(r"\b" + re.escape(n) + r"(?:s|es)?\b", t)
                ),
                None,
            )
            named = re.search(r"\bfrom (.+?)(?:,|$)", t)
            if named:
                query = named[1]
            suggestion = False
            if not query and not cuisine and os.getenv("GEMINI_API_KEY"):
                yield event("progress", "Looking for a dish you might like…")
                proposal = await suggest(t, names, cuisines)
                trace.append(
                    dict(
                        name="Gemini",
                        args={
                            "result": "suggestion"
                            if proposal
                            else "unavailable"
                            if proposal is False
                            else "clarification"
                        },
                        ok=proposal is not False,
                    )
                )
                if proposal:
                    query, cuisine = proposal
                    suggestion = True
                elif proposal is False:
                    yield event(
                        "progress",
                        "Suggestions are unavailable. Trying a direct menu search…",
                    )
            if not (
                query
                or cuisine
                or re.search(
                    r"\b(spicy|light|lunch|dinner|breakfast|jain|vegetarian|veg|meal)\b",
                    t,
                )
            ):
                yield event("clarify", "What dish or cuisine would you like?")
                return
            if q < 1 or q > 99 or cap <= cart["total"]:
                yield event("clarify", "Please check quantity and remaining budget.")
                return
            yield event("progress", "Finding open kitchens and checking menus…")
            results = await call(
                "search_restaurants",
                query=query,
                cuisine=cuisine,
                diet=diet,
                max_eta=eta,
            )
            candidates = []
            for r in results["restaurants"]:
                if items and items[0]["restaurant_id"] != r["id"]:
                    continue
                menu = await call("get_menu", restaurant_id=r["id"])
                for d in menu["dishes"]:
                    if not d["allowed"] or not safe(d, constraints):
                        continue
                    if (
                        query
                        and query not in (r["name"] if named else d["name"]).lower()
                    ):
                        continue
                    if eta and d["eta"] > eta or "spicy" in t and d["spice_level"] < 4:
                        continue
                    if "light" in t and d["spice_level"] > 2:
                        continue
                    candidates.append(d)
                if any(d["price"] * q + cart["total"] <= cap for d in candidates):
                    break
            fits = [d for d in candidates if d["price"] * q + cart["total"] <= cap]
            if not fits:
                high = bool(
                    candidates and min(d["price"] for d in candidates) * q > 2000
                )
                yield event(
                    "refuse",
                    "Above ₹2,000 and over budget. Would you like fewer portions? A larger order needs a budget change and second confirmation."
                    if high
                    else "No verified match within your constraints. Would you like a different dish?",
                    extra=high,
                )
                return
            d = max(fits, key=lambda d: (d["rating"], -d["eta"]))
            if suggestion:
                yield event(
                    "suggest",
                    f"How about {d['name']} at {R[d['restaurant_id']]['name']} for ₹{d['price']} each?",
                    command=f"add {q} x {d['id'].lower()} under ₹{cap}",
                    label=f"Add {q} × {d['name']} · ₹{q * d['price']}",
                )
                return
            await call("add_to_cart", dish_id=d["id"], quantity=q, budget=cap)
        yield event(
            "preview",
            "Please review. Nothing has been ordered yet.",
            data=await call("preview_order"),
        )
    except ValueError as err:
        yield event("error", str(err))
    finally:
        trace_out.extend(trace)


async def stream(t, cid, p, token):
    trace = []
    try:
        async with connect(token) as session:
            async for line in respond(t, cid, p, session, trace):
                yield line
    except Exception:
        logging.exception("MCP communication failed")
        yield event(
            "error",
            "Connection interrupted. Check your cart and orders before retrying.",
        )
    for entry in trace:
        yield event("tool", **entry)
