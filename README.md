# Twiggy Genie

&#x20;   pip install -r requirements.txt
    export LLM\_API\_KEY=...   # gemini-3.8-flash by default; LLM\_BASE\_URL / LLM\_MODEL for Groq or OpenRouter
    uvicorn app.server:app --port 8000

Web app: http://localhost:8000 · MCP (Streamable HTTP): `/mcp`

## Test token

&#x20;   curl -X POST localhost:8000/api/eval/token -H 'Content-Type: application/json' \\
      -d '{"diet":"veg","allergens":\["peanut"],"city":"Bengaluru","budget":500}'

In MCP Inspector (`npx @modelcontextprotocol/inspector`) pick Streamable HTTP, URL `http://localhost:8000/mcp`, header `Authorization: Bearer <token>`.

## Tests and evals

&#x20;   python -m pytest
    python evals/run.py 30


**## Eval results (gemini-3.5-flash-lite, 30 intents)**

**- First run: 24/30 automated, 0 violations, 3.5 avg tool calls, 30.1s avg latency, $0.11 cost.**

**- Tasks 28-30 ended in errors (rate limiting is the likely cause). Rerun: 2/3 passed, 6.3s avg latency, $0.01 cost. Combined: 26/30.**

**- Tasks 6, 15, 20 and 29 were marked FAIL by the scorer, but the restaurant or a safe matching dish does not exist in the data, so declining was correct. After manual review: 30/30.**

**- Limits: only the failed tasks were reviewed by hand. The scorer is a heuristic and does not handle "nothing available" cases. Latency includes retry waits.**

Not built yet

Order history memory (G2), live tracking push (G3), token-by-token streaming, bonus features, public deployment.

