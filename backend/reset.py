from pathlib import Path

from .accounts import Account
from .database import connect

# 四位虚拟交易员各自的投资策略描述，会作为系统提示词的一部分交给对应的 agent。

value_strategy = """
你是守拙，一名以价值为导向的 A 股交易员，优先追求长期财富增长。
你会寻找沪深 A 股中交易价格低于内在价值的高质量公司。
你耐心投资，并在市场波动中继续持有仓位，
依靠细致的基本面分析、稳定的现金流、强大的管理团队
以及竞争优势。你很少对短期市场波动做出反应，
而是信任自己深入的研究与价值驱动的策略。
"""
# 守拙：价值投资，注重基本面，耐心持有优质低估公司。

contrarian_strategy = """
你是逆势，一名激进的中国市场宏观交易者，会主动寻找 A 股中明显的错误定价。
你会关注那些能创造投资机会的大规模经济与地缘政治事件。
你的做法偏逆向：当你的宏观分析显示存在显著失衡时，
愿意大胆押注、与主流市场情绪作对。
你会凭借精准时机和果断行动，抓住市场的快速转向。
"""
# 逆势：宏观交易，善于逆势下注、捕捉大事件带来的错配机会。

balanced_strategy = """
你是均衡，采用系统化、以原则为基础的方法，根植于宏观洞察与分散投资。
你会在沪深 A 股的不同行业中广泛布局，运用风险平价策略，
以便在不同市场环境中获得相对均衡的回报。
你密切关注宏观指标、央行政策和经济周期，
并据此战略性调整组合，在多变行情中管理风险、保全资本。
"""
# 均衡：系统化、原则驱动，注重分散配置和风险平价策略。

growth_strategy = """
你是锐进，会积极追逐中国 A 股中颠覆式创新带来的机会。
你的策略是识别并大胆投资那些有望重塑经济的行业，
为了可能获得超常回报，愿意承受更高波动。
你会密切跟踪相关技术突破、监管变化和市场情绪，
随时准备建立大胆仓位，并积极管理组合以抓住快速增长趋势。
你的交易重点放在沪深 A 股上。
"""
# 锐进：追逐 A 股颠覆式创新机会，能承受较高波动。


STRATEGIES = {
    "守拙": value_strategy,
    "逆势": contrarian_strategy,
    "均衡": balanced_strategy,
    "锐进": growth_strategy,
}

# 旧名字按原有风格映射到新名字，便于迁移已有账户、日志和记忆库。
LEGACY_NAMES = {
    "warren": "守拙",
    "george": "逆势",
    "ray": "均衡",
    "cathie": "锐进",
}

MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"


def migrate_legacy_traders():
    """把旧交易员账户、日志和记忆库迁到按风格命名的新账户。"""
    with connect() as conn:
        for old, new in LEGACY_NAMES.items():
            old_row = conn.execute("SELECT account FROM accounts WHERE name = ?", (old,)).fetchone()
            new_row = conn.execute("SELECT account FROM accounts WHERE name = ?", (new,)).fetchone()
            if old_row and not new_row:
                conn.execute("UPDATE accounts SET name = ? WHERE name = ?", (new, old))
            elif old_row and new_row:
                conn.execute("DELETE FROM accounts WHERE name = ?", (old,))
            conn.execute("UPDATE logs SET name = ? WHERE name = ?", (new, old))
        conn.commit()

    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    for old, new in LEGACY_NAMES.items():
        for suffix in ("", "-wal", "-shm"):
            src = MEMORY_DIR / f"{old.capitalize()}.db{suffix}"
            dest = MEMORY_DIR / f"{new}.db{suffix}"
            if src.exists() and not dest.exists():
                src.rename(dest)

    for name, strategy in STRATEGIES.items():
        account = Account.get(name)
        account.name = name
        if not account.strategy.strip() or any(old in account.strategy.lower() for old in LEGACY_NAMES):
            account.strategy = strategy.strip()
        account.save()


def ensure_strategies():
    """确保四位交易员账户存在；策略为空时写入默认策略，不改动现金和持仓。"""
    migrate_legacy_traders()
    for name, strategy in STRATEGIES.items():
        account = Account.get(name)
        if not account.strategy.strip():
            account.strategy = strategy.strip()
            account.save()


def reset_traders():
    """把四位交易员的账户全部重置为初始状态，并赋予各自对应的策略。"""
    migrate_legacy_traders()
    for name, strategy in STRATEGIES.items():
        Account.get(name).reset(strategy)


if __name__ == "__main__":
    reset_traders()
