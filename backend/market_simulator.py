"""在没有配置行情数据 API key 时使用的模拟股价。

用平滑的“值噪声（value noise）”算法，为某个股票代码在某一时刻生成一个看起来
可信的价格。价格完全由股票代码和时间戳共同决定，所以相同的输入永远得到相同
的价格；而且价格的变化是像真实股票那样缓慢起伏的，而不是随机乱跳。
"""

import hashlib
import math
from datetime import datetime, timezone

EPOCH = datetime(2025, 1, 1, tzinfo=timezone.utc)
SWING = 0.4  # 价格相对于基准水平能波动多远（占基准价格的比例）
OCTAVES = 5  # 噪声的叠加层数，从缓慢的日内趋势到更细微的盘中抖动


def _seed(ticker: str) -> int:
    """由股票代码推导出一个稳定的整数种子，跨进程也能保持一致。"""
    digest = hashlib.sha256(ticker.upper().encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _lattice(seed: int, n: int) -> float:
    """在整数点 n 处生成一个可复现的、落在 [-1, 1] 区间的伪随机值。"""
    digest = hashlib.sha256(f"{seed}:{n}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF * 2 - 1


def _noise(seed: int, x: float) -> float:
    """在 x 附近的两个格点之间做平滑插值，得到连续的噪声值。"""
    low = math.floor(x)
    t = x - low
    smooth = t * t * (3 - 2 * t)
    return _lattice(seed, low) * (1 - smooth) + _lattice(seed, low + 1) * smooth


def _wander(seed: int, x: float) -> float:
    """把若干个不同频率的噪声层叠加起来，形成“大趋势+小抖动”的自然形态。"""
    total = 0.0
    normaliser = 0.0
    amplitude = 1.0
    frequency = 1.0
    for _ in range(OCTAVES):
        total += amplitude * _noise(seed, x * frequency)
        normaliser += amplitude
        amplitude /= 2
        frequency *= 2
    return total / normaliser


def simulated_price(ticker: str, when: datetime | None = None) -> float:
    """为指定股票代码返回一个看起来可信、平滑变化的模拟股价。"""
    when = when or datetime.now(timezone.utc)
    seed = _seed(ticker)
    base = 20 + seed % 480
    days = (when - EPOCH).total_seconds() / 86400
    return round(base * (1 + SWING * _wander(seed, days)), 2)
