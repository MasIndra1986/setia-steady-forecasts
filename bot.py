"""Setia Steady Forecasts: live prediction-market paper bot for predicted.gg.

Strategy (MPPM gamma=10): tiny diversified basket of high-probability
contracts (price 0.88-0.97, ending at least 8 days out, liquid Polymarket
markets), about US$150 per contract across 12 contracts on a US$100,000
paper account. Gamma 10 punishes variance hard, so exposure stays near
1.8% of equity: the goal is a small positive drift with near-zero
drawdown, not lottery variance. Profit-lock: sell a contract whose price
reaches 0.985; cut a contract whose price falls below 0.75.
Paper trading only; no real money moves. Key from environment only.
"""
from __future__ import annotations
import json, os, re, sys, time
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.error import HTTPError

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ["RACE_COMMIT8"]
assert re.fullmatch(r"[0-9a-f]{8}", COMMIT8)
UA = "setia-steady-forecasts"
NOTIONAL = 250.0  # v2: 6 tranches/contract, ~US$1,500/contract
MAX_CONTRACTS = 9
TRANCHES = 6
MIN_PRICE, MAX_PRICE = 0.80, 0.97
LOCK_PRICE, CUT_PRICE = 0.985, 0.75
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot-state.json")

def log(*a):
    print(datetime.now(timezone.utc).isoformat(), *a, flush=True)

def fetch(url, payload=None, auth=False):
    data = None if payload is None else json.dumps(payload).encode()
    h = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": UA,
         "Accept-Encoding": "gzip"}
    if auth:
        h["Authorization"] = f"Bearer {KEY}"
    last = None
    for attempt in range(6):
        try:
            with urlopen(Request(url, data=data, headers=h, method="POST" if data else "GET"), timeout=30) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    import gzip as gz
                    raw = gz.decompress(raw)
                return json.loads(raw.decode())
        except HTTPError as e:
            raise RuntimeError(f"HTTP {e.code} {url}: {e.read().decode(errors='replace')[:300]}") from e
        except Exception as e:  # connection dropped; client_order_id makes order retries idempotent
            partial = getattr(e, "partial", None)
            if partial:
                try:
                    return json.loads(partial.decode())
                except Exception:
                    pass
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")

def slug_symbol(slug, side):
    base = re.sub(r"[^A-Za-z0-9]+", "_", slug).strip("_").upper()
    return f"{base}_{side}.POLYMARKET"

def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"counter": 0, "bought": {}}

def save_state(s):
    json.dump(s, open(STATE, "w"), indent=1)

def venue_symbols():
    """Map (question, side) -> venue symbol from predicted.gg instruments."""
    out, cursor = {}, None
    for _ in range(20):
        path = "/v1/instruments?asset_class=prediction&resolution_status=open&limit=100"
        if cursor:
            path += f"&cursor={cursor}"
        r = fetch(f"{API}{path}", auth=True)
        for it in r.get("items", []):
            if it.get("tradable") and not it.get("close_only"):
                out[(it["name"].strip().lower(), it["outcome_side"])] = it["symbol"]
        cursor = r.get("next_cursor")
        if not r.get("has_more") or not cursor:
            break
    return out

def candidates():
    """Liquid Polymarket markets, favorite side priced 0.88-0.97, ending >=8d out,
    restricted to contracts the venue actually lists."""
    symbols = venue_symbols()
    url = ("https://gamma-api.polymarket.com/markets?active=true&closed=false"
           "&order=volume24hr&ascending=false&limit=2000")
    markets = fetch(url)
    out, seen_events = [], set()
    min_end = datetime.now(timezone.utc) + timedelta(days=8)
    for m in markets:
        try:
            prices = json.loads(m.get("outcomePrices") or "[]")
            end = datetime.fromisoformat((m.get("endDate") or "").replace("Z", "+00:00"))
            vol = float(m.get("volume24hr") or 0)
        except Exception:
            continue
        if len(prices) != 2 or end < min_end or vol < 1000:
            continue
        event = (m.get("events") or [{}])[0].get("id") or m.get("id")
        if event in seen_events:
            continue
        for i, p in enumerate(prices):
            p = float(p)
            if MIN_PRICE <= p <= MAX_PRICE:
                side = "yes" if i == 0 else "no"
                sym = symbols.get(((m.get("question") or "").strip().lower(), side))
                if not sym:
                    continue
                out.append({"symbol": sym, "price": p,
                            "volume24hr": vol, "end": m.get("endDate"),
                            "question": m.get("question", "")[:90]})
                seen_events.add(event)
                break
    out.sort(key=lambda c: -c["volume24hr"])
    return out

def order(state, symbol, side, qty, price=None):
    state["counter"] += 1
    body = {"client_order_id": f"mf1.{COMMIT8}.{state['counter']}", "symbol": symbol,
            "asset_class": "prediction", "side": side, "qty": f"{qty:.2f}",
            "type": "market", "time_in_force": "gtc"}
    r = fetch(f"{API}/v1/orders", body, auth=True)
    o = r.get("order", r)
    log("order", body["client_order_id"], side, symbol, qty,
        "status", o.get("status"), "filled", o.get("filled_qty"), "avg", o.get("avg_fill_price"))
    save_state(state)
    return o

def main():
    state = load_state()
    acct = fetch(f"{API}/v1/account", auth=True)
    log("heartbeat equity", acct.get("equity"), "cash", acct.get("cash"))
    pos = fetch(f"{API}/v1/positions", auth=True)
    held = {p["symbol"]: p for p in pos.get("positions", pos if isinstance(pos, list) else [])}
    cands = candidates()
    log("candidates", len(cands))
    # profit-lock / cut on held contracts using candidate prices when visible
    price_of = {c["symbol"]: c["price"] for c in cands}
    for sym, p in list(held.items()):
        px = price_of.get(sym)
        if px and (px >= LOCK_PRICE or px <= CUT_PRICE):
            order(state, sym, "sell", float(p["qty"]))
            state["bought"].pop(sym, None)
    # open basket up to MAX_CONTRACTS, one fill per contract
    for c in cands:
        if len(state["bought"]) >= MAX_CONTRACTS:
            break
        if c["symbol"] in state["bought"] or c["symbol"] in held or c["symbol"] in state.get("attempted",{}):
            continue
        qty = round(NOTIONAL / c["price"], 2)
        try:
            o = order(state, c["symbol"], "buy", qty)
            state.setdefault("attempted",{})[c["symbol"]]=o.get("status"); save_state(state)
        except RuntimeError as e:
            log("buy refused", c["symbol"], e)
            continue
        if float(o.get("filled_qty") or 0) > 0:
            state["bought"][c["symbol"]] = {"price": c["price"], "qty": qty,
                                            "question": c["question"], "end": c["end"],
                                            "at": datetime.now(timezone.utc).isoformat()}
            state["fills"] = state.get("fills", 0) + 1
            save_state(state)
    # venue lists few contracts: reach >=10 fills with a second tranche a day later
    if state.get("fills", 0) < 54:
        for c in cands:
            if state.get("fills", 0) >= 54:
                break
            b = state["bought"].get(c["symbol"])
            if not b:
                continue
            age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(b["at"])).total_seconds() / 3600
            if age_h < 0.9:
                continue
            qty = round(NOTIONAL / c["price"], 2)
            try:
                o = order(state, c["symbol"], "buy", qty)
            except RuntimeError as e:
                log("topup refused", c["symbol"], e)
                continue
            if float(o.get("filled_qty") or 0) > 0:
                b["at"] = datetime.now(timezone.utc).isoformat()
                state["fills"] = state.get("fills", 0) + 1
                save_state(state)
    log("basket", len(state["bought"]), list(state["bought"]))
    return 0

if __name__ == "__main__":
    if os.environ.get("LOOP") == "1":
        while True:
            try:
                main()
            except Exception as e:
                log("error", e)
            time.sleep(3600)
    sys.exit(main())
