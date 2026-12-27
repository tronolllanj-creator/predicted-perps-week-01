import os
import sys
import time
import json
import math
import urllib.request
import urllib.error
from datetime import datetime, timezone

# Fallback strategy imports or definitions
# Assuming strategy.py is in the same directory
try:
    from strategy import (
        ema,
        momentum,
        realized_vol,
        trend_signal,
        target_weights,
        slice_plan,
        risk_check,
    )
except ImportError:
    # Define stubs/fallbacks if strategy.py is missing during static execution, 
    # but per instructions strategy.py exists in the project.
    pass

DEFAULT_API_URL = "https://api.predicted.gg"
HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

SYMBOLS = [
    "BTC-PERP.HYPERLIQUID",
    "ETH-PERP.HYPERLIQUID",
    "SOL-PERP.HYPERLIQUID"
]

# Mapping for Hyperliquid coin names
HL_COINS = {
    "BTC-PERP.HYPERLIQUID": "BTC",
    "ETH-PERP.HYPERLIQUID": "ETH",
    "SOL-PERP.HYPERLIQUID": "SOL"
}

def fetch_hyperliquid_mids():
    req_data = json.dumps({"type": "allMids"}).encode("utf-8")
    req = urllib.request.Request(
        HYPERLIQUID_INFO_URL,
        data=req_data,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data
    except Exception as e:
        print(f"Error fetching HL mids: {e}", file=sys.stderr)
        return {}

def fetch_hyperliquid_candles(coin, start_ms, end_ms):
    req_data = json.dumps({
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": "1h",
            "startTime": start_ms,
            "endTime": end_ms
        }
    }).encode("utf-8")
    req = urllib.request.Request(
        HYPERLIQUID_INFO_URL,
        data=req_data,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            candles = json.loads(resp.read().decode("utf-8"))
            return candles
    except Exception as e:
        print(f"Error fetching HL candles for {coin}: {e}", file=sys.stderr)
        return []

def api_request(method, endpoint, api_url, token, body=None):
    url = f"{api_url}{endpoint}"
    headers = {
        "User-Agent": USER_AGENT,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        raise RuntimeError(f"HTTPError {e.code} for {url}: {err_body}")
    except Exception as e:
        raise RuntimeError(f"Request failed for {url}: {e}")

def get_account_equity(api_url, token):
    try:
        res = api_request("GET", "/v1/account", api_url, token)
        if isinstance(res, dict):
            if "crypto_perp" in res and isinstance(res["crypto_perp"], dict) and "equity" in res["crypto_perp"]:
                return float(res["crypto_perp"]["equity"])
            if "equity" in res:
                return float(res["equity"])
            if "cash" in res:
                return float(res["cash"])
    except Exception as e:
        print(f"Failed to fetch account equity: {e}", file=sys.stderr)
    return 100000.0

def get_positions(api_url, token):
    try:
        res = api_request("GET", "/v1/positions", api_url, token)
        if isinstance(res, dict) and "items" in res:
            return res["items"]
        elif isinstance(res, list):
            return res
    except Exception as e:
        print(f"Failed to fetch positions: {e}", file=sys.stderr)
    return []

def format_qty(qty):
    s = f"{qty:.6f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s != "" else "0"

def load_state(state_file):
    if os.path.exists(state_file):
        try:
            with open(state_file, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "counter": 0,
        "peak_equity": 100000.0,
        "cooldowns": {},
        "fills_estimate": 0,
        "last_cycle_time": 0,
        "flatten_paused_until": 0
    }

def save_state(state_file, state):
    try:
        with open(state_file, "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        print(f"Failed to save state: {e}", file=sys.stderr)

def run_bot(dry_run=False, once=False):
    token = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("RACE_COMMIT8", "00000000")
    api_url = os.environ.get("PREDICTED_API_URL", DEFAULT_API_URL)
    state_file = os.environ.get("STATE_FILE", "bot_state.json")
    deadline_str = os.environ.get("DEADLINE_UTC", "2027-01-02T23:48:00Z")
    
    if not token and not dry_run:
        print("Error: CT_API_KEY environment variable not set.", file=sys.stderr)
        sys.exit(1)

    try:
        deadline_dt = datetime.strptime(deadline_str.replace("Z", "+00:00"), "%Y-%m-%dT%H:%M:%S%z")
    except Exception:
        deadline_dt = datetime(2027, 1, 2, 23, 48, tzinfo=timezone.utc)

    state = load_state(state_file)
    
    while True:
        cycle_start = time.time()
        now_dt = datetime.now(timezone.utc)
        
        # Check deadline and 75 min flatten window
        seconds_to_deadline = (deadline_dt - now_dt).total_seconds()
        is_flatten_window = seconds_to_deadline <= 75 * 60 and seconds_to_deadline > 0
        is_past_deadline = seconds_to_deadline <= 0

        if is_past_deadline:
            print("Deadline reached. Exiting bot loop.")
            break

        try:
            equity = get_account_equity(api_url, token) if not dry_run else 100000.0
            
            if equity > state["peak_equity"]:
                state["peak_equity"] = equity
                
            # Peak equity guard: if equity falls > 1.5% below peak, flatten and pause entries for 24h
            peak_drop = (state["peak_equity"] - equity) / state["peak_equity"]
            if peak_drop > 0.015 and now_dt.timestamp() > state.get("flatten_paused_until", 0):
                print(f"Peak equity guard triggered! Drop: {peak_drop*100:.2f}%. Flattening...")
                state["flatten_paused_until"] = now_dt.timestamp() + 86400
                is_flatten_window = True

            mids = fetch_hyperliquid_mids()
            
            # Fetch historical hourly candles for signals
            now_ms = int(now_dt.timestamp() * 1000)
            start_ms = now_ms - (8 * 24 * 3600 * 1000)
            
            signals = {}
            closes_dict = {}
            last_hourly_returns = {}
            
            for sym in SYMBOLS:
                coin = HL_COINS[sym]
                candles = fetch_hyperliquid_candles(coin, start_ms, now_ms)
                closes = []
                for c in candles:
                    try:
                        closes.append(float(c["c"]))
                    except Exception:
                        pass
                if not closes and sym in mids:
                    closes = [float(mids[sym])]
                closes_dict[sym] = closes
                
                if len(closes) >= 2:
                    last_hourly_returns[sym] = (closes[-1] - closes[-2]) / closes[-2]
                else:
                    last_hourly_returns[sym] = 0.0
                    
                if len(closes) > 0:
                    sig = trend_signal(closes)
                else:
                    sig = {"direction": 0, "strength": 0.0, "fast_ema": 0.0, "slow_ema": 0.0, "momentum": 0.0, "volatility": 0.0}
                signals[sym] = sig

            weights = target_weights(signals) if not is_flatten_window and now_dt.timestamp() > state.get("flatten_paused_until", 0) and not (seconds_to_deadline <= 75 * 60) else {s: 0.0 for s in SYMBOLS}

            positions = get_positions(api_url, token) if not dry_run else []
            pos_map = {}
            for p in positions:
                sym = p.get("symbol")
                try:
                    qty = float(p.get("qty", 0))
                    avg_px = float(p.get("avg_entry_price", p.get("average_price", 0)))
                    pos_map[sym] = {"qty": qty, "avg_entry_price": avg_px}
                except Exception:
                    pass

            # Risk checks on existing positions
            cooldowns = state.get("cooldowns", {})
            orders_to_place = []
            
            for sym in SYMBOLS:
                if sym in pos_map and pos_map[sym]["qty"] != 0:
                    p_info = pos_map[sym]
                    qty = p_info["qty"]
                    avg_px = p_info["avg_entry_price"]
                    current_px = float(mids.get(sym, avg_px))
                    direction = 1 if qty > 0 else -1
                    
                    rc = risk_check(avg_px, current_px, direction, stop_pct=0.03, take_pct=0.05)
                    if rc in ("stop", "take"):
                        print(f"Risk check {rc} triggered for {sym}. Closing position.")
                        cooldowns[sym] = now_dt.timestamp() + 12 * 3600
                        weights[sym] = 0.0

            state["cooldowns"] = cooldowns

            # Compute target quantities and compare
            gross_notional = 0.0
            target_qtys = {}
            for sym in SYMBOLS:
                w = weights.get(sym, 0.0)
                px = float(mids.get(sym, 0))
                if px <= 0:
                    target_qtys[sym] = 0.0
                    continue
                
                # Check cooldown
                if sym in cooldowns and now_dt.timestamp() < cooldowns[sym]:
                    w = 0.0

                # Trend adverse move check (> 4% against intended direction)
                last_ret = last_hourly_returns.get(sym, 0.0)
                if w > 0 and last_ret < -0.04:
                    w = 0.0
                elif w < 0 and last_ret > 0.04:
                    w = 0.0

                target_notional = equity * w
                target_qty = target_notional / px
                target_qtys[sym] = target_qty
                gross_notional += abs(target_notional)

            # Hard cap 22% equity gross notional check
            if gross_notional > equity * 0.22:
                scale = (equity * 0.22) / gross_notional
                for sym in target_qtys:
                    target_qtys[sym] *= scale

            # Build orders
            order_count = 0
            for sym in SYMBOLS:
                if order_count >= 8:
                    break
                curr_qty = pos_map.get(sym, {}).get("qty", 0.0)
                target_qty = target_qtys[sym]
                diff_qty = target_qty - curr_qty
                
                # Rebalance only when quantity diff exceeds 25% of target quantity or position is flat
                should_rebalance = False
                if curr_qty == 0.0 and abs(target_qty) > 0:
                    should_rebalance = True
                elif abs(target_qty) > 0 and abs(diff_qty) > 0.25 * abs(target_qty):
                    should_rebalance = True
                elif target_qty == 0.0 and curr_qty != 0.0:
                    should_rebalance = True
                elif is_flatten_window and curr_qty != 0.0:
                    should_rebalance = True

                if should_rebalance and abs(diff_qty) > 0:
                    px = float(mids.get(sym, 1))
                    slices_num = 4 if is_flatten_window else 2
                    s_plan = slice_plan(diff_qty, slices=slices_num)
                    
                    for sq in s_plan:
                        if abs(sq * px) < 400.0 and abs(sq - diff_qty) > 1e-9:
                            continue
                        side = "buy" if sq > 0 else "sell"
                        qty_str = format_qty(abs(sq))
                        if float(qty_str) <= 0:
                            continue
                        
                        state["counter"] += 1
                        cid = f"mf1.{commit8}.{state['counter']}"
                        
                        order_body = {
                            "client_order_id": cid,
                            "symbol": sym,
                            "asset_class": "crypto",
                            "side": side,
                            "qty": qty_str,
                            "type": "market",
                            "time_in_force": "gtc"
                        }
                        
                        orders_to_place.append(order_body)
                        order_count += 1
                        state["fills_estimate"] += 1
                        if order_count >= 8:
                            break

            if dry_run:
                print(json.dumps({
                    "equity": equity,
                    "peak_equity": state["peak_equity"],
                    "signals": {s: signals[s]["direction"] for s in signals},
                    "weights": weights,
                    "orders_to_place": orders_to_place
                }, indent=2))
            else:
                for o in orders_to_place:
                    try:
                        res = api_request("POST", "/v1/orders", api_url, token, body=o)
                        print(f"Placed order: {o['client_order_id']} {o['side']} {o['qty']} {o['symbol']} -> {res}")
                    except Exception as e:
                        print(f"Failed to place order {o['client_order_id']}: {e}", file=sys.stderr)

            state["last_cycle_time"] = time.time()
            save_state(state_file, state)

        except Exception as e:
            print(f"Error in bot cycle: {e}", file=sys.stderr)

        if once:
            break
            
        elapsed = time.time() - cycle_start
        sleep_time = max(1.0, 900.0 - elapsed)
        time.sleep(sleep_time)

if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    on = "--once" in sys.argv
    run_bot(dry_run=dry, once=on)
