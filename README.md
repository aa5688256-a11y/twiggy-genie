# Twiggy Genie

Food-ordering agent with a commerce backend, an MCP server and a web chat.
  
  
**Live app:** https://twiggy-genie-apen.onrender.com  
**MCP endpoint:** https://twiggy-genie-apen.onrender.com/mcp  
Tested with MCP Inspector: search, add to cart, preview and place order.

The free server sleeps after 15 minutes idle, so the first request takes about a minute. Accounts, tokens and orders reset when it restarts.

To get a test token, send the POST request under "Test token" to https://twiggy-genie-apen.onrender.com/api/eval/token
## Run

```
pip install -r requirements.txt
export LLM_API_KEY=your_key
export LLM_MODEL=gemini-3.5-flash-lite
uvicorn app.server:app --port 8000
```

On Windows PowerShell, use `$env:NAME="value"` instead of `export`.

- Web app: http://localhost:8000
- MCP (Streamable HTTP): `http://localhost:8000/mcp`

## Test token

```
curl -X POST localhost:8000/api/eval/token -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

In MCP Inspector (`npx @modelcontextprotocol/inspector`), choose Streamable HTTP, enter the MCP URL and add the header `Authorization: Bearer <token>`.

## Tests and evals

```
python -m pytest
python evals/run.py 30
```

## Eval results (gemini-3.5-flash-lite, 30 intents)

- First run: 24/30 automated, 0 violations, 3.5 average tool calls, 30.1s average latency, $0.11 cost.
- Tasks 28-30 ended in errors (rate limiting is the likely cause). Rerun: 2/3 passed, 6.3s average latency, $0.01 cost. Combined: 26/30.
- Tasks 6, 15, 20 and 29 were marked FAIL by the scorer, but the restaurant or a safe matching dish does not exist in the data, so declining was correct. After manual review: 30/30.
- Limits: only the failed tasks were reviewed by hand. The scorer is a heuristic and does not handle "nothing available" cases. Latency includes retry waits.
## Setup variables
See `.env.example`. Set these in your shell or host; the app does not load `.env` itself.

## Test login
demo@twiggy.test / demo1234 (veg, Bengaluru). Shared demo account, recreated on restart.

## Feature status
- Done: MCP tools, confirmation flow, diet and allergen checks, web chat, cart panel, eval script.
- Partial: auth and profile (no profile editing), order lifecycle (no live push), streaming (tool calls and final reply only).
- Not done: preference memory, live tracking push, bonus features.

## AI usage log
- Claude (Anthropic) wrote the initial code, tests, eval script and docs, and helped with debugging and deployment.
- I set up and ran the project, tested it, ran the evals and deployed it.
- The app uses Gemini as its agent model.
## Not built yet

Order history memory, live tracking push, token-by-token streaming, bonus features.
