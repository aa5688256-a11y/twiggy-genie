# Architecture
Browser → FastAPI → Genie (`agent.py`) → MCP `/mcp` → `core.py` → SQLite + seed JSON.

- **Confirmation id in code:** a model can be talked into anything; the server cannot. The id is bound to user and cart, single use, expires in 5 minutes.
- **Human yes:** MCP cannot prove a user approved, so external clients rely on their tool approval. Genie also blocks `place_order` unless this turn is an explicit yes to an earlier preview, twice above ₹2,000.
- **Safety:** diet and allergens are filtered in search and menus and rechecked at add, preview and place.
- **Injection:** restaurant descriptions are never returned by any tool.
- **Ask vs act:** one question only when no sensible choice exists (prompt-driven).
- **Assumptions:** `is_open` decides closed (not `open_hours`); travel at 25 km/h straight line from the user's coordinates or the city centre; order status is derived from elapsed time (`SIM_STEP_SECONDS`).
- **Limits:** SQLite and in-memory chat history mean a single instance with a persistent disk; tokens do not expire; no rate limiting.

## Diagram
```mermaid
flowchart LR
  Browser --> API[FastAPI] --> Genie --> MCP[MCP /mcp] --> Core[core.py]
  Client[External MCP client] --> MCP
  Genie --> Gemini
  Core --> DB[(SQLite)]
  Core --> Seed[Seed JSON]
```

## Data model
- users: id, email, password hash, profile
- tokens: token hash, user id
- carts: user id, items
- confirms: id, user id, cart snapshot, expiry
- orders: id, user id, items, total, time placed, ETA, cancelled
- restaurants and dishes: read from JSON

## Trade-offs
- SQLite is simple but resets on the free host; Postgres would persist.
- One process keeps chat history in memory, so it cannot scale out.
