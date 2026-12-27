import hashlib
import inspect
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field, ValidationError, create_model
from starlette.requests import Request

from dotenv import load_dotenv

load_dotenv(".env")
import commerce as c
from genie import stream


class StrictMCP(FastMCP):
    async def call_tool(self, name, arguments):
        if name not in models:
            raise ValueError("Unknown tool")
        models[name].model_validate(arguments)
        return await super().call_tool(name, arguments)


mcp = StrictMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "localhost:*",
            "127.0.0.1:*",
            *os.getenv("PUBLIC_HOST", "").split(","),
        ],
        allowed_origins=[
            "http://localhost:*",
            "http://127.0.0.1:*",
            *["https://" + h for h in os.getenv("PUBLIC_HOST", "").split(",") if h],
        ],
    ),
)
models = {}
for fn in c.functions:
    mcp.add_tool(fn)
    params = inspect.signature(fn).parameters
    models[fn.__name__] = create_model(
        fn.__name__,
        __base__=c.Input,
        **{
            k: (
                p.annotation,
                ... if p.default is inspect.Parameter.empty else p.default,
            )
            for k, p in params.items()
        },
    )


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class Auth:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in [
            "/",
            "/health",
            "/api/signup",
            "/api/login",
            "/api/eval/token",
        ]:
            return await self.app(scope, receive, send)
        h = Request(scope).headers.get("authorization", "")
        t = h[7:] if h[:7].lower() == "bearer " else ""
        try:
            with c.tx() as db:
                c.user(db, t)
        except PermissionError:
            return await JSONResponse(
                {"detail": "Sign in again"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
        ctx = c.token.set(t)
        try:
            await self.app(scope, receive, send)
        finally:
            c.token.reset(ctx)


app = Auth(api)


@api.exception_handler(RequestValidationError)
async def invalid(req, e):
    return JSONResponse(
        {"detail": "Check required fields, coordinates and allergen names."}, 422
    )


@api.exception_handler(ValueError)
async def error(req, e):
    return JSONResponse(
        {
            "detail": str(e)
            if not isinstance(e, ValidationError)
            else "Invalid arguments"
        },
        400,
    )


@api.get("/")
def home():
    return FileResponse("index.html")


@api.get("/health")
def health():
    return {"restaurants": len(c.R), "dishes": len(c.D)}


class Credentials(c.Input):
    email: str = Field(pattern=r"^\S+@\S+\.\S+$", max_length=200)
    password: str = Field(min_length=10, max_length=128)


class Signup(Credentials):
    profile: c.Profile


def derive(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=67108864
    )


@api.post("/api/signup")
def signup(body: Signup):
    salt = secrets.token_bytes(16)
    try:
        return c.create(
            body.profile.model_dump(),
            body.email.lower(),
            salt + derive(body.password, salt),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered")


@api.post("/api/login")
def login(body: Credentials):
    with c.tx() as db:
        row = db.execute(
            "SELECT id,password FROM users WHERE email=?", (body.email.lower(),)
        ).fetchone()
    if not row or not secrets.compare_digest(
        row[1][16:], derive(body.password, row[1][:16])
    ):
        raise HTTPException(401, "Invalid credentials")
    with c.tx() as db:
        return c.session(db, row[0])


@api.post("/api/eval/token")
def evaluate(body: c.Profile):
    return c.create(body.model_dump())


@api.get("/api/profile")
def profile():
    with c.state() as s:
        return dict(**s["profile"], orders=list(s["orders"]))


@api.put("/api/profile")
def update(body: c.Profile):
    with c.state() as s:
        s.update(profile=body.model_dump(), preview=None, cart={}, limit=body.budget)
        return s["profile"]


@api.post("/api/tools/{name}")
def invoke(name: str, args: dict):
    if name not in models:
        raise HTTPException(404)
    return getattr(c, name)(**models[name].model_validate(args).model_dump())


class Chat(c.Input):
    text: str = Field(min_length=1, max_length=500)
    confirmation_id: str | None = Field(None, max_length=128)


@api.post("/api/chat")
async def chat(body: Chat):
    with c.state() as s:
        p = s["profile"]
    return StreamingResponse(
        stream(body.text.lower(), body.confirmation_id, p, c.token.get()),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )


api.mount("/", mcp.streamable_http_app())
