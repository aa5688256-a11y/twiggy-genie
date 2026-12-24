"""Commerce logic. Every guardrail lives here, so API, MCP and Genie share it."""
import hashlib, hmac, json, math, os, secrets, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).parent.parent
STEP = int(os.getenv("SIM_STEP_SECONDS", "30"))
STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
load = lambda n: json.loads((ROOT / "data" / f"{n}.json").read_text())
R = {r["id"]: r for r in load("restaurants")}
D = {d["id"]: d for d in load("dishes")}
db = sqlite3.connect(os.getenv("DB_PATH", "twiggy.db"), check_same_thread=False, isolation_level=None)
db.row_factory = sqlite3.Row
db.executescript("""
create table if not exists users(id integer primary key, email text unique, pw text, profile text);
create table if not exists tokens(hash text primary key, user_id int);
create table if not exists carts(user_id int primary key, items text);
create table if not exists confirms(id text primary key, user_id int, cart text, expires real);
create table if not exists orders(id text primary key, user_id int, items text, total int, placed real, eta int, cancelled int default 0);
""")

def one(sql, *a):
    return db.execute(sql, a).fetchone()

sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

def pw_hash(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()

def issue(uid):
    t = secrets.token_urlsafe(32)
    db.execute("insert into tokens values(?,?)", (sha(t), uid))
    return t

def create_user(profile, email=None, password=None):
    cur = db.execute("insert into users(email,pw,profile) values(?,?,?)",
                     (email, pw_hash(password) if password else None, json.dumps(profile)))
    return issue(cur.lastrowid)

def login(email, password):
    u = one("select * from users where email=?", email)
    if not u or not hmac.compare_digest(u["pw"], pw_hash(password, u["pw"].split("$")[0])):
        raise ValueError("Invalid email or password")
    return issue(u["id"])

def auth(token):
    u = one("select u.id,u.profile from tokens t join users u on u.id=t.user_id where hash=?", sha(token))
    return {"id": u["id"], **json.loads(u["profile"])} if u else None

def problem(u, d):
    norm = lambda a: a.lower().strip().replace(" ", "_").rstrip("s")
    bad = {norm(a) for a in d["allergens"]} & {norm(a) for a in u["allergens"]}
    if bad: return f"contains your allergen: {', '.join(bad)}"
    if d["veg_type"] not in DIETS[u["diet"]] or (u["diet"] == "jain" and not d["jain_friendly"]):
        return f"breaks your {u['diet']} diet"

def eta(u, r, prep):
    city = [x for x in R.values() if x["city"] == r["city"]]
    lat = u.get("lat") or sum(x["lat"] for x in city) / len(city)
    lng = u.get("lng") or sum(x["lng"] for x in city) / len(city)
    km = 111 * math.hypot(r["lat"] - lat, (r["lng"] - lng) * math.cos(math.radians(lat)))
    return round(prep + km * 2.4)  # 25 km/h

# Restaurant descriptions are deliberately never returned: untrusted text cannot reach a model.
def pub(u, r, d):
    keys = ("id", "name", "price", "veg_type", "jain_friendly", "spice_level", "allergens", "rating")
    return {**{k: d[k] for k in keys}, "eta_minutes": eta(u, r, d["prep_minutes"])}

def menu(u, rid):
    r = R.get(rid)
    if not r: raise ValueError("Unknown restaurant")
    return {"restaurant_id": rid, "name": r["name"], "is_open": r["is_open"],
            "dishes": [pub(u, r, d) for d in D.values() if d["restaurant_id"] == rid and not problem(u, d)]}

def search(u, query=None, cuisine=None, veg_only=False, max_price=None, min_rating=0, max_eta=None,
           min_spice=1, max_spice=5):
    found = {}
    for d in D.values():
        r = R[d["restaurant_id"]]
        if (r["city"].lower() != u["city"].lower() or not r["is_open"] or problem(u, d) or r["rating"] < min_rating
                or (cuisine and cuisine.lower() != r["cuisine"].lower())
                or (query and not all(w in f"{d['name']} {r['name']}".lower() for w in query.lower().split()))
                or (veg_only and d["veg_type"] != "veg") or (max_price and d["price"] > max_price)
                or not min_spice <= d["spice_level"] <= max_spice
                or (max_eta and eta(u, r, d["prep_minutes"]) > max_eta)):
            continue
        found.setdefault(r["id"], []).append(d)
    top = sorted(found, key=lambda i: -R[i]["rating"])[:5]
    return [{"restaurant_id": i, "name": R[i]["name"], "cuisine": R[i]["cuisine"], "rating": R[i]["rating"],
             "dishes": [pub(u, R[i], d) for d in sorted(found[i], key=lambda d: -d["rating"])[:4]]} for i in top]

def items(u):
    c = one("select items from carts where user_id=?", u["id"])
    return json.loads(c["items"]) if c else {}

def view(u):
    cart = items(u)
    lines = [{"dish_id": i, "name": D[i]["name"], "quantity": q, "price": D[i]["price"]} for i, q in cart.items()]
    rid = D[next(iter(cart))]["restaurant_id"] if cart else None
    return {"restaurant_id": rid, "restaurant": R[rid]["name"] if rid else None, "items": lines,
            "total": sum(x["price"] * x["quantity"] for x in lines)}

def add(u, dish_id, quantity=1, mode="add", replace=False):
    d, cart = D.get(dish_id), items(u)
    if not d: raise ValueError("Unknown dish")
    qty = quantity + (cart.get(dish_id, 0) if mode == "add" else 0)
    if quantity < 0 or qty > 50: raise ValueError("Quantity must be 0-50")
    if qty:
        if why := problem(u, d): raise ValueError(f"Blocked: {d['name']} {why}")
        if not R[d["restaurant_id"]]["is_open"]: raise ValueError("Restaurant is closed")
        if any(D[i]["restaurant_id"] != d["restaurant_id"] for i in cart):
            if not replace: raise ValueError("Cart has another restaurant. Ask the user, then pass replace=true")
            cart = {}
        cart[dish_id] = qty
    else:
        cart.pop(dish_id, None)
    db.execute("replace into carts values(?,?)", (u["id"], json.dumps(cart)))
    return view(u)

def check(u, cart):
    if not cart: raise ValueError("Cart is empty")
    for i in cart:
        if why := problem(u, D[i]): raise ValueError(f"Blocked: {D[i]['name']} {why}")
        if not R[D[i]["restaurant_id"]]["is_open"]: raise ValueError("Restaurant is closed")

def cart_eta(u, cart):
    return eta(u, R[D[next(iter(cart))]["restaurant_id"]], max(D[i]["prep_minutes"] for i in cart))

def preview(u, max_total=None):
    cart, v = items(u), view(u)
    check(u, cart)
    if max_total and v["total"] > max_total: raise ValueError(f"Total ₹{v['total']} exceeds limit ₹{max_total}")
    cid = secrets.token_urlsafe(12)
    db.execute("insert into confirms values(?,?,?,?)", (cid, u["id"], json.dumps(cart), time.time() + 300))
    warn = [f"Over your usual budget of ₹{u['budget']}"] if v["total"] > u["budget"] else []
    if v["total"] > 2000: warn.append("Above ₹2,000: ask the user a second time")
    return {**v, "confirmation_id": cid, "eta_minutes": cart_eta(u, cart),
            "needs_second_confirmation": v["total"] > 2000, "warnings": warn}

def place(u, confirmation_id, acknowledge_high_value=False):
    c = one("select * from confirms where id=? and user_id=?", confirmation_id, u["id"])
    cart = items(u)
    if not c or c["expires"] < time.time() or json.loads(c["cart"]) != cart:
        raise ValueError("Invalid, used, expired or outdated confirmation id. Call preview_order again")
    check(u, cart)
    total = view(u)["total"]
    if total > 2000 and not acknowledge_high_value:
        raise ValueError("Above ₹2,000: get a second yes, then set acknowledge_high_value=true")
    oid, mins = "O" + secrets.token_hex(5), cart_eta(u, cart)
    db.execute("delete from confirms where user_id=?", (u["id"],))
    db.execute("delete from carts where user_id=?", (u["id"],))
    db.execute("insert into orders(id,user_id,items,total,placed,eta) values(?,?,?,?,?,?)",
               (oid, u["id"], json.dumps(cart), total, time.time(), mins))
    return track(u, oid)

def track(u, order_id):
    o = one("select * from orders where id=? and user_id=?", order_id, u["id"])
    if not o: raise ValueError("Order not found")
    status = "CANCELLED" if o["cancelled"] else STATES[min(int((time.time() - o["placed"]) // STEP), 4)]
    return {"order_id": order_id, "status": status, "total": o["total"], "eta_minutes": o["eta"]}

def cancel(u, order_id):
    if track(u, order_id)["status"] not in STATES[:2]: raise ValueError("Too late to cancel")
    db.execute("update orders set cancelled=1 where id=?", (order_id,))
    return track(u, order_id)
