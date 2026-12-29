from backend.backtest import Bar, run_blind_backtest, run_leaked_backtest


BARS = [
    Bar("2026-01-05", 10.0),
    Bar("2026-01-06", 10.5),
    Bar("2026-01-07", 9.8),
    Bar("2026-01-08", 10.6),
    Bar("2026-01-09", 9.7),
    Bar("2026-01-12", 10.8),
]


def causal_policy(visible: list[Bar]) -> str:
    if len(visible) < 2:
        return "hold"
    return "buy" if visible[-1].close > visible[-2].close else "sell"


def leaked_policy(visible: list[Bar], future: Bar | None) -> str:
    if future is None:
        return "hold"
    return "buy" if future.close > visible[-1].close else "sell"


def test_blind_backtest_never_exposes_future_bars():
    seen_lengths = []

    def tracking_policy(visible: list[Bar]) -> str:
        seen_lengths.append(len(visible))
        if visible:
            assert visible[-1].date == BARS[len(visible) - 1].date
            assert all(bar.date <= visible[-1].date for bar in visible)
        return causal_policy(visible)

    result = run_blind_backtest(BARS, tracking_policy)
    assert seen_lengths == list(range(1, len(BARS) + 1))
    assert result.visible_until == [bar.date for bar in BARS]
    assert result.leaked is False


def test_leaked_policy_outperforms_when_future_is_visible():
    blind = run_blind_backtest(BARS, causal_policy)
    leaked = run_leaked_backtest(BARS, leaked_policy)
    assert leaked.leaked is True
    assert leaked.equity[-1] > blind.equity[-1]


def test_blind_engine_does_not_use_leaked_visibility():
    leaked = run_leaked_backtest(BARS, leaked_policy)
    blind = run_blind_backtest(BARS, causal_policy)
    assert leaked.visible_until[0] == BARS[1].date
    assert blind.visible_until[0] == BARS[0].date
