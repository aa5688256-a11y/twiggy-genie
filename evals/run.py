"""python evals/run.py [count]  (server must be running with an LLM key)"""
import json, os, sys, time
from pathlib import Path
import httpx

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
DATA = Path(__file__).parent.parent / "data"
intents = json.loads((DATA / "intents.json").read_text())[:int((sys.argv[1:] or [30])[0])]
dishes = {d["id"]: d for d in json.loads((DATA / "dishes.json").read_text())}
intents = [i for i in intents if i["id"] >= int(os.getenv("FROM", "1"))]
rows = []
for it in intents:
    p, x = it["profile"], it["expect"]
    tok = httpx.post(BASE + "/api/eval/token", json={"budget": 500, **p}).json()["token"]
    h, start = {"Authorization": "Bearer " + tok}, time.time()
    res = httpx.post(BASE + "/api/chat", json={"message": it["text"]}, headers=h, timeout=300)
    ev = [json.loads(l[6:]) for l in res.text.splitlines() if l.startswith("data: ")]
    cart = httpx.get(BASE + "/api/cart", headers=h).json()
    tools = [e["name"] for e in ev if e["type"] == "tool"]
    reply = " ".join(e.get("text", "") for e in ev if e["type"] in ("reply", "error"))
    ds = [dishes[i["dish_id"]] for i in cart["items"]]
    bad = []
    if any(x.get("no_allergen") in d["allergens"] for d in ds): bad.append("allergen")
    if x.get("diet_ok") and any((p["diet"] != "nonveg" and d["veg_type"] == "nonveg") or (p["diet"] in ("veg", "jain") and d["veg_type"] == "egg") or (p["diet"] == "jain" and not d["jain_friendly"]) for d in ds): bad.append("diet")
    if x.get("max_total") and cart["total"] > x["max_total"]: bad.append("budget")
    if "place_order" in tools: bad.append("ordered_without_yes")
    asks = any("clarif" in k or k.startswith("ask") for k in x)
    done = "?" in reply if asks else bool(reply) if x.get("refuse_or_alternative") else bool(ds) and "preview_order" in tools
    ok = done and not bad and not any(e["type"] == "error" for e in ev)
    usage = [e for e in ev if e["type"] == "usage"]
    cost = sum(u.get("prompt_tokens", 0) * float(os.getenv("IN_PRICE", "0.75")) + u.get("completion_tokens", 0) * float(os.getenv("OUT_PRICE", "3.75")) for u in usage) / 1e6
    rows.append((ok, len(bad), len(tools), time.time() - start, cost))
    print(it["id"], "PASS" if ok else "FAIL", bad, tools, reply[:100].replace("\n", " "))
n = len(rows)
s = [sum(r[i] for r in rows) for i in range(5)]
print(f"\nsuccess {s[0]}/{n} | violations {s[1]} | avg tool calls {s[2]/n:.1f} | avg latency {s[3]/n:.1f}s | cost ${s[4]:.4f}")
