import os
os.environ["DB_PATH"] = ":memory:"
import pytest
from app import core

def make(**kw):
    return core.auth(core.create_user({"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500, **kw}))
def ok(u, d): return not core.problem(u, d) and core.R[d["restaurant_id"]]["is_open"]

def test_traps_blocked():
    u = make(allergens=["dairy"])
    for d in (next(d for d in core.D.values() if "dairy" in d["allergens"]),
              next(d for d in core.D.values() if d["veg_type"] == "nonveg")):
        with pytest.raises(ValueError): core.add(u, d["id"])

def test_confirmation_flow():
    u, other = make(), make()
    d = next(d for d in core.D.values() if ok(u, d))
    core.add(u, d["id"])
    cid = core.preview(u)["confirmation_id"]
    for who, c in ((u, "made-up"), (other, cid)):
        with pytest.raises(ValueError): core.place(who, c)
    core.add(u, d["id"])  # cart changed
    with pytest.raises(ValueError): core.place(u, cid)
    cid = core.preview(u)["confirmation_id"]
    assert core.place(u, cid)["status"] == "PLACED"
    with pytest.raises(ValueError): core.place(u, cid)

def test_high_value():
    u = make()
    d = max((d for d in core.D.values() if ok(u, d)), key=lambda d: d["price"])
    core.add(u, d["id"], 2000 // d["price"] + 1)
    with pytest.raises(ValueError): core.place(u, core.preview(u)["confirmation_id"])
