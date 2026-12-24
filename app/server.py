import json, os
from typing import Literal
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from . import agent, core

class Dish(BaseModel):
    id: str; name: str; price: int; veg_type: str; jain_friendly: bool
    spice_level: int; allergens: list[str]; rating: float; eta_minutes: int
class Restaurant(BaseModel):
    restaurant_id: str; name: str; cuisine: str; rating: float; dishes: list[Dish]
class Menu(BaseModel):
    restaurant_id: str; name: str; is_open: bool; dishes: list[Dish]
class Line(BaseModel):
    dish_id: str; name: str; quantity: int; price: int
class Cart(BaseModel):
    restaurant_id: str | None; restaurant: str | None; items: list[Line]; total: int
class Preview(Cart):
    confirmation_id: str; eta_minutes: int; needs_second_confirmation: bool; warnings: list[str]
class Order(BaseModel):
    order_id: str; status: str; total: int; eta_minutes: int

mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

def user(header):
    u = core.auth((header or "").removeprefix("Bearer ").strip())
    if not u: raise HTTPException(401, "Invalid bearer token")
    return u
def me(ctx): return user(ctx.request_context.request.headers.get("authorization"))

@mcp.tool()
def search_restaurants(ctx: Context, query: str | None = None, cuisine: str | None = None, veg_only: bool = False,
                       max_price: int | None = None, min_rating: float = 0, max_eta: int | None = None,
                       min_spice: int = 1, max_spice: int = 5) -> list[Restaurant]:
    """Open restaurants in the user's city with dishes safe for their profile. query matches dish/restaurant names."""
    return core.search(me(ctx), query, cuisine, veg_only, max_price, min_rating, max_eta, min_spice, max_spice)

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> Menu:
    """Menu filtered to the user's diet and allergens."""
    return core.menu(me(ctx), restaurant_id)

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1, mode: Literal["add", "set"] = "add",
                replace: bool = False) -> Cart:
    """Add a dish, or mode='set' to change quantity (0 removes). replace=true empties another restaurant's cart."""
    return core.add(me(ctx), dish_id, quantity, mode, replace)

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return core.view(me(ctx))

@mcp.tool()
def preview_order(ctx: Context, max_total: int | None = None) -> Preview:
    """Price the cart and get a 5-minute confirmation id. Show it to the user and wait for yes."""
    return core.preview(me(ctx), max_total)

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str, acknowledge_high_value: bool = False) -> Order:
    """Place the order, only after the user approved the preview."""
    return core.place(me(ctx), confirmation_id, acknowledge_high_value)

@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Order status."""
    return core.track(me(ctx), order_id)

@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel before preparation starts."""
    return core.cancel(me(ctx), order_id)
if not core.one("select 1 from users where email=?", "demo@twiggy.test"):
    core.create_user({"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
                     "demo@twiggy.test", "demo1234")
mcp_app = mcp.streamable_http_app()
app = FastAPI(lifespan=lambda _: mcp.session_manager.run())

@app.middleware("http")
async def guard_mcp(request, call_next):
    if request.url.path.startswith("/mcp"):
        try: user(request.headers.get("authorization"))
        except HTTPException: return JSONResponse({"error": "unauthorized"}, 401)
    return await call_next(request)

@app.exception_handler(ValueError)
async def bad(_, e): return JSONResponse({"error": str(e)}, 400)

class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: int = Field(500, gt=0)
    address: str = ""
    lat: float | None = None
    lng: float | None = None
class Signup(Profile):
    email: str; password: str = Field(min_length=8)
class Login(BaseModel):
    email: str; password: str
class Chat(BaseModel):
    message: str

@app.post("/api/eval/token")
def eval_token(p: Profile): return {"token": core.create_user(p.model_dump())}
@app.post("/api/signup")
def signup(s: Signup):
    if core.one("select 1 from users where email=?", s.email): raise HTTPException(409, "Email already registered")
    return {"token": core.create_user(s.model_dump(exclude={"email", "password"}), s.email, s.password)}
@app.post("/api/login")
def log_in(b: Login): return {"token": core.login(b.email, b.password)}
@app.get("/api/search")
def api_search(q: str | None = None, cuisine: str | None = None, veg: bool = False, max_price: int | None = None,
               min_rating: float = 0, max_eta: int | None = None, authorization: str = Header("")):
    return core.search(user(authorization), q, cuisine, veg, max_price, min_rating, max_eta)
@app.get("/api/cart")
def api_cart(authorization: str = Header("")): return core.view(user(authorization))

@app.post("/api/chat")
async def chat(c: Chat, authorization: str = Header("")):
    u = user(authorization)
    url = os.getenv("MCP_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp")
    async def events():
        try:
            async for e in agent.run(u, authorization, url, c.message):
                yield f"data: {json.dumps(e)}\n\n"
        except Exception as ex:
            yield f"data: {json.dumps({'type': 'error', 'text': str(ex)})}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream")

@app.get("/")
def index(): return FileResponse(core.ROOT / "web" / "index.html")
app.mount("/", mcp_app)
