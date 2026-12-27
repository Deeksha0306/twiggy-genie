import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from seed import read

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Money = Annotated[int, Field(gt=0, le=100000)]
Dish = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
Key = Annotated[str, Field(min_length=1, max_length=128)]
centers = {
    "Bengaluru": (12.972, 77.595),
    "Mumbai": (19.076, 72.878),
    "Delhi": (28.614, 77.209),
    "Hyderabad": (17.385, 78.487),
    "Chennai": (13.083, 80.271),
    "Pune": (18.52, 73.857),
}
R = {
    x["id"]: {k: v for k, v in x.items() if k != "description"}
    for x in read("restaurants")
}
D = {x["id"]: x for x in read("dishes")}
menus = {r: [] for r in R}
for d in D.values():
    menus[d["restaurant_id"]].append(d)


def normalize(a):
    a = a.strip().lower().replace(" ", "_")
    return {
        "peanuts": "peanut",
        "milk": "dairy",
        "eggs": "egg",
        "tree_nuts": "tree_nut",
        "soya": "soy",
    }.get(a, a)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Profile(Input):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str
    budget: Money = 500
    address: str = Field(default="City centre", min_length=1, max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @field_validator("allergens")
    @classmethod
    def labels(cls, v):
        v = [a for a in map(normalize, v) if a not in ("", "none", "no allergies")]
        if set(v) - {
            "egg",
            "dairy",
            "tree_nut",
            "peanut",
            "soy",
            "gluten",
            "shellfish",
        }:
            raise ValueError("Use supported dataset allergens only")
        return v

    @model_validator(mode="after")
    def valid(self):
        if self.city not in centers or (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Select a supported city and supply both coordinates or neither"
            )
        return self


db = os.getenv("DB", "twiggy.db")


@contextmanager
def tx():
    c = sqlite3.connect(db, timeout=10)
    try:
        with c:
            c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


with tx() as c:
    c.execute(
        "CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,password BLOB,state TEXT)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,uid INTEGER,expires REAL)"
    )
token = ContextVar("token", default="")


def digest(t):
    return hashlib.sha256(t.encode()).hexdigest()


def session(c, uid):
    t = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)", (digest(t), uid, time.time() + 86400)
    )
    return {"token": t}


def create(p, email=None, password=None):
    s = dict(profile=p, cart={}, preview=None, orders={}, limit=p["budget"])
    with tx() as c:
        return session(
            c,
            c.execute(
                "INSERT INTO users(email,password,state) VALUES(?,?,?)",
                (email, password, json.dumps(s)),
            ).lastrowid,
        )


def user(c, t):
    row = c.execute(
        "SELECT id,state FROM users JOIN sessions ON id=uid WHERE hash=? AND expires>?",
        (digest(t), time.time()),
    ).fetchone()
    if not row:
        raise PermissionError("Sign in again")
    return row[0], json.loads(row[1])


@contextmanager
def state():
    with tx() as c:
        uid, s = user(c, token.get())
        yield s
        c.execute("UPDATE users SET state=? WHERE id=?", (json.dumps(s), uid))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def eligible(d, diet):
    return (
        diet == "nonveg"
        or d["veg_type"] == "veg"
        and (diet != "jain" or d["jain_friendly"])
        or diet == "eggetarian"
        and d["veg_type"] == "egg"
    )


def safe(d, p):
    labels = set(d["allergens"])
    if d["veg_type"] == "egg":
        labels.add("egg")
    for label, pat in [
        ("shellfish", "prawn|crab"),
        ("dairy", "paneer|butter|rasmalai"),
        ("peanut", "peanut"),
    ]:
        if re.search(pat, d["name"], re.I):
            labels.add(label)
    return eligible(d, p["diet"]) and not labels.intersection(p["allergens"])


def eta(d, p):
    r = R[d["restaurant_id"]]
    a, b = centers[p["city"]] if p["lat"] is None else (p["lat"], p["lng"])
    return d["prep_minutes"] + math.ceil(
        111 * math.hypot(a - r["lat"], (b - r["lng"]) * math.cos(math.radians(a))) * 2
    )


def snapshot(s):
    p = s["profile"]
    items = []
    total = 0
    for k, q in s["cart"].items():
        d = D[k]
        r = R[d["restaurant_id"]]
        check(r["is_open"] and r["city"] == p["city"], "Restaurant unavailable")
        check(safe(d, p), "Diet or allergy conflict")
        items.append(dict(**d, quantity=q, restaurant=r["name"], eta=eta(d, p)))
        total += q * d["price"]
    check(
        total <= s["limit"],
        "Over budget. Change your profile or reduce quantity.",
    )
    return dict(
        items=items, total=total, budget=s["limit"], extra_required=total > 2000
    )


def search_restaurants(
    city: Key | None = None,
    cuisine: Key | None = None,
    diet: Diet | None = None,
    max_price: Money | None = None,
    min_rating: Annotated[float, Field(ge=0, le=5)] = 0,
    max_eta: Annotated[int, Field(gt=0, le=1440)] | None = None,
    query: Key | None = None,
) -> dict:
    """Open restaurants with at least one matching safe dish. Query matches dish or restaurant."""
    with state() as s:
        p = s["profile"]
        out = []
        for k, r in R.items():
            if (
                not r["is_open"]
                or r["city"] != (city or p["city"])
                or r["rating"] < min_rating
                or (cuisine or "").lower() not in r["cuisine"].lower()
            ):
                continue
            loc = p if r["city"] == p["city"] else dict(p, city=r["city"], lat=None)
            options = [
                d
                for d in menus[k]
                if safe(d, p)
                and eligible(d, diet or p["diet"])
                and d["price"] <= min(max_price or p["budget"], p["budget"])
                and (query or "").lower() in (d["name"] + " " + r["name"]).lower()
                and eta(d, loc) <= (max_eta or 10**7)
            ]
            if options:
                out.append(
                    dict(
                        **r,
                        from_price=min(d["price"] for d in options),
                        fastest=min(eta(d, loc) for d in options),
                    )
                )
        return {"restaurants": sorted(out, key=lambda r: -r["rating"])}


def get_menu(restaurant_id: Annotated[str, Field(pattern="^R[0-9]{3}$")]) -> dict:
    """Return a menu annotated for the current profile."""
    with state() as s:
        check(restaurant_id in R, "Unknown restaurant")
        p = s["profile"]
        r = R[restaurant_id]
        return dict(
            restaurant=r,
            dishes=[
                dict(
                    **d,
                    eta=eta(d, p),
                    allowed=safe(d, p)
                    and r["is_open"]
                    and r["city"] == p["city"]
                    and d["price"] <= p["budget"],
                )
                for d in menus[restaurant_id]
            ],
        )


def authorize_lines(cart, lines, limit):
    # Internal only. Never expose a tool for minting a budget approval.
    with state() as s:
        check(snapshot(s) == cart, "Cart changed. Please request the dishes again.")
        check(0 < limit <= 100000, "Invalid budget")
        ticket = secrets.token_urlsafe(24)
        s["batch"] = dict(
            ticket=ticket, lines=lines, limit=limit, expires=time.time() + 30, cart=cart
        )
        return ticket


def add_to_cart(
    dish_id: Dish,
    quantity: Annotated[int, Field(ge=0, le=99)] = 1,
    mode: Literal["add", "set"] = "add",
    swap_from: Dish | None = None,
    budget: Money | None = None,
    batch_ticket: Key | None = None,
) -> dict:
    """Add units, set absolute quantity (0 removes), or atomically replace swap_from. Budget tightens cart cap."""
    with state() as s:
        check(dish_id in D, "Unknown dish")
        cart = s["cart"]
        batch = s.pop("batch", None)
        if batch_ticket:
            check(
                batch
                and batch["ticket"] == batch_ticket
                and batch["expires"] > time.time()
                and batch["cart"] == snapshot(s),
                "Cart changed or approval expired.",
            )
            for k, n in batch["lines"]:
                check(k in D and 1 <= n <= 99, "Invalid dish or quantity")
                check(
                    not cart
                    or D[next(iter(cart))]["restaurant_id"] == D[k]["restaurant_id"],
                    "One restaurant per cart",
                )
                cart[k] = cart.get(k, 0) + n
                check(cart[k] <= 99, "Quantity exceeds 99")
            s.update(limit=batch["limit"], preview=None)
            return snapshot(s)
        if swap_from:
            check(swap_from in cart and quantity, "Invalid replacement")
            del cart[swap_from]
        if quantity:
            check(
                not cart
                or D[next(iter(cart))]["restaurant_id"] == D[dish_id]["restaurant_id"],
                "One restaurant per cart",
            )
            cart[dish_id] = quantity + (cart.get(dish_id, 0) if mode == "add" else 0)
            check(cart[dish_id] <= 99, "Quantity exceeds 99")
        else:
            check(dish_id in cart, "Missing cart item")
            del cart[dish_id]
        s["limit"] = (
            min(s["limit"], budget or s["limit"]) if cart else s["profile"]["budget"]
        )
        s["preview"] = None
        return snapshot(s)


def view_cart() -> dict:
    """Read current quantities, ETA and total in INR."""
    with state() as s:
        return snapshot(s)


def preview_order() -> dict:
    """Issue a single-use five-minute quote. Show to user before placing."""
    with state() as s:
        check(s["cart"], "Empty cart")
        s["preview"] = dict(
            **snapshot(s),
            confirmation_id=secrets.token_urlsafe(24),
            expires=time.time() + 300,
            address=s["profile"]["address"],
        )
        return s["preview"]


def place_order(confirmation_id: Key, extra_confirmed: bool = False) -> dict:
    """Only after explicit approval of this quote. Above INR 2000 obtain a second approval."""
    with state() as s:
        x = s["preview"]
        cart = snapshot(s)
        check(
            x
            and x["confirmation_id"] == confirmation_id
            and time.time() < x["expires"]
            and all(x[k] == v for k, v in cart.items()),
            "Invalid or expired confirmation. Preview again.",
        )
        if cart["extra_required"] and not (x.get("asked") and extra_confirmed):
            x["asked"] = True
            return dict(**x, status="AWAITING_SECOND_CONFIRMATION")
        k = secrets.token_hex(12)
        s["orders"][k] = dict(
            **cart,
            order_id=k,
            created=time.time(),
            status="PLACED",
            address=x["address"],
        )
        s.update(cart={}, preview=None, limit=s["profile"]["budget"])
        return s["orders"][k]


def status(s, k):
    check(k in s["orders"], "Order not found")
    o = s["orders"][k]
    if o["status"] != "CANCELLED":
        o["status"] = [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ][min(4, max(0, int((time.time() - o["created"]) / 60)))]
    return o


def track_order(order_id: Key) -> dict:
    """Track simulated delivery."""
    with state() as s:
        return status(s, order_id)


def cancel_order(order_id: Key) -> dict:
    """Cancel before preparation begins."""
    with state() as s:
        o = status(s, order_id)
        check(o["status"] in ("PLACED", "ACCEPTED"), "Too late or already cancelled")
        o["status"] = "CANCELLED"
        return o


functions = [
    search_restaurants,
    get_menu,
    add_to_cart,
    view_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
]
