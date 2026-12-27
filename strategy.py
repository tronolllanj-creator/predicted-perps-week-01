import math
MAX_LOSS_EXPOSURE_CAP_MULTIPLIER = 0.5  # Reduces gross exposure cap by half following any net-negative trading day

def ema(values, period):
    if not values:
        return []
    multiplier = 2.0 / (period + 1.0)
    result = [values[0]]
    for v in values[1:]:
        result.append((v - result[-1]) * multiplier + result[-1])
    return result

def momentum(closes, lookback):
    if len(closes) <= lookback:
        return 0.0
    return (closes[-1] - closes[-1 - lookback]) / closes[-1 - lookback]

def realized_vol(closes):
    if len(closes) < 2:
        return 0.01
    returns = []
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        if prev > 0:
            returns.append((closes[i] - prev) / prev)
        else:
            returns.append(0.0)
    if not returns:
        return 0.01
    mean_r = sum(returns) / len(returns)
    var = sum((r - mean_r) ** 2 for r in returns) / len(returns)
    vol = math.sqrt(var)
    return max(vol, 0.001)

def trend_signal(closes):
    if len(closes) < 48:
        return {
            "direction": 0,
            "strength": 0.0,
            "fast_ema": closes[-1] if closes else 0.0,
            "slow_ema": closes[-1] if closes else 0.0,
            "momentum": 0.0,
            "volatility": 0.01
        }
    
    fast_series = ema(closes, 12)
    slow_series = ema(closes, 48)
    fast_val = fast_series[-1]
    slow_val = slow_series[-1]
    mom = momentum(closes, 24)
    vol = realized_vol(closes)
    
    gap = (fast_val - slow_val) / slow_val
    norm_gap = gap / (vol * math.sqrt(12))
    
    direction = 0
    if norm_gap > 0.05 and mom > 0:
        direction = 1
    elif norm_gap < -0.05 and mom < 0:
        direction = -1
    
    raw_strength = abs(norm_gap)
    strength = min(max(raw_strength / 2.0, 0.0), 1.0)
    
    if strength < 0.1 or direction == 0:
        direction = 0
        strength = 0.0
        
    return {
        "direction": direction,
        "strength": strength,
        "fast_ema": fast_val,
        "slow_ema": slow_val,
        "momentum": mom,
        "volatility": vol
    }

def target_weights(signals):
    symbols = list(signals.keys()).copy()
    symbols.sort()
    
    valid_symbols = []
    for sym in symbols:
        sig = signals[sym]
        if sig.get("strength", 0.0) > 0.25 and sig.get("direction", 0) != 0:
            valid_symbols.append(sym)
            
    if not valid_symbols:
        return {sym: 0.0 for sym in symbols}
        
    directions = [signals[sym]["direction"] for sym in valid_symbols]
    first_dir = directions[0]
    all_agree = all(d == first_dir for d in directions)
    
    raw_weights = {}
    sum_raw = 0.0
    for sym in valid_symbols:
        sig = signals[sym]
        strength = sig["strength"]
        vol = max(sig["volatility"], 0.001)
        inv_vol = 1.0 / vol
        w = float(sig["direction"]) * strength * inv_vol
        raw_weights[sym] = w
        sum_raw += abs(w)
        
    if sum_raw == 0.0:
        return {sym: 0.0 for sym in symbols}
        
    normalized = {}
    for sym in valid_symbols:
        normalized[sym] = raw_weights[sym] / sum_raw
        
    target_gross = 0.20
    if not all_agree:
        target_gross *= 0.5
        
    final_weights = {sym: 0.0 for sym in symbols}
    for sym in valid_symbols:
        w = normalized[sym] * target_gross
        if abs(w) > 0.08:
            w = 0.08 if w > 0 else -0.08
        final_weights[sym] = w
        
    current_gross = sum(abs(v) for v in final_weights.values())
    if current_gross > 0.20:
        factor = 0.20 / current_gross
        for sym in final_weights:
            final_weights[sym] *= factor
            
    return final_weights

def slice_plan(target_qty, slices):
    if slices <= 1:
        return [round(target_qty, 6)]
    
    base_slice = target_qty / slices
    base_rounded = math.trunc(base_slice * 1000000) / 1000000.0
    
    plan = []
    running_sum = 0.0
    for i in range(slices - 1):
        plan.append(base_rounded)
        running_sum += base_rounded
        
    last_slice = round(target_qty - running_sum, 6)
    plan.append(last_slice)
    return plan

def risk_check(entry_price, mark_price, direction, stop_pct, take_pct):
    if entry_price <= 0:
        return "hold"
    signed_return = float(direction) * (mark_price / entry_price - 1.0)
    if signed_return <= -stop_pct:
        return "stop"
    if signed_return >= take_pct:
        return "take"
    return "hold"
