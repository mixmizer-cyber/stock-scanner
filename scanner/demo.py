"""ข้อมูลจำลองสำหรับทดสอบระบบโดยไม่ต้องต่อเน็ต (python -m scanner.main --demo)"""
import numpy as np
import pandas as pd


def _ohlc(closes, vols, seed=0, wick=0.004):
    rng = np.random.default_rng(seed)
    closes = np.asarray(closes, float)
    opens = np.concatenate([[closes[0]], closes[:-1]])
    hi = np.maximum(opens, closes) * (1 + rng.uniform(0, wick, len(closes)))
    lo = np.minimum(opens, closes) * (1 - rng.uniform(0, wick, len(closes)))
    return opens, hi, lo, closes, np.asarray(vols, float)


def _frame(o, h, l, c, v, end="2026-12-18"):
    idx = pd.bdate_range(end=end, periods=len(c))
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=idx)


def _noise(n, level, amp, seed):
    r = np.random.default_rng(seed)
    return level * (1 + r.uniform(-amp, amp, n))


def flat(seed=1):
    c = _noise(300, 50, 0.01, seed)
    o, h, l, c, v = _ohlc(c, _noise(300, 1e6, 0.15, seed + 1), seed)
    return _frame(o, h, l, c, v)


def turn_start(seed=2):
    down = np.linspace(100, 40, 190)
    base = _noise(100, 40, 0.012, seed)
    c = np.concatenate([down, base, [43.2]])
    v = np.concatenate([_noise(190, 1.5e6, 0.1, seed), _noise(90, 0.9e6, 0.1, seed + 1),
                        _noise(10, 0.4e6, 0.1, seed + 2), [3.5e6]])
    o, h, l, c, v = _ohlc(c, v, seed)
    o[-1] = 40.2
    h[-1] = 43.3
    l[-1] = 40.0
    return _frame(o, h, l, c, v)


def breakout_prep(seed=3):
    up = np.linspace(30, 48, 160)
    base = _noise(139, 48, 0.035, seed)
    base[-1] = 48
    c = np.concatenate([up, base, [50.4]])
    v = np.concatenate([_noise(160, 1e6, 0.1, seed), _noise(139, 0.9e6, 0.1, seed + 1), [3e6]])
    o, h, l, c, v = _ohlc(c, v, seed)
    o[-1] = 48.8
    h[-1] = 50.5
    l[-1] = 48.7
    h[-45:-1] = np.minimum(h[-45:-1], 50.0)
    return _frame(o, h, l, c, v)


def pause_1(seed=4):
    down = np.linspace(100, 40, 190)
    base = _noise(100, 40, 0.012, seed)
    spike = [43.2]
    post = [43.4, 43.6, 43.5, 43.7]
    c = np.concatenate([down, base, spike, post])
    v = np.concatenate([_noise(190, 1.5e6, 0.1, seed), _noise(90, 0.9e6, 0.1, seed + 1),
                        _noise(10, 0.4e6, 0.1, seed + 2), [3.5e6], [1.2e6, 0.9e6, 0.6e6, 0.5e6]])
    o, h, l, c, v = _ohlc(c, v, seed, wick=0.002)
    j = len(c) - 5
    o[j], h[j], l[j] = 40.2, 43.3, 40.0
    return _frame(o, h, l, c, v)


def demo_prices():
    return {
        "DEMOA.BK": turn_start(), "DEMOB.BK": breakout_prep(), "DEMOC.BK": pause_1(),
        "DEMOD.BK": flat(), "DEMOE": turn_start(12), "DEMOF.HK": flat(7),
    }
