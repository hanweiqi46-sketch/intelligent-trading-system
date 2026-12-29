"""录制并回放交易轨迹，用于检查风控和 Agent 行为是否退化。"""

from dataclasses import dataclass, field

from .accounts import Account


@dataclass
class TrajectoryStep:
    action: str
    symbol: str = ""
    quantity: int = 0
    rationale: str = "replay"
    ok: bool = True
    error: str = ""


@dataclass
class Trajectory:
    name: str
    steps: list[TrajectoryStep] = field(default_factory=list)

    def record(self, step: TrajectoryStep) -> None:
        self.steps.append(step)

    def actions(self) -> list[str]:
        return [step.action for step in self.steps]

    def failures(self) -> list[TrajectoryStep]:
        return [step for step in self.steps if not step.ok]


def replay_orders(account: Account, steps: list[TrajectoryStep]) -> Trajectory:
    """按录制顺序回放下单动作，并记录每一步是否被执行。"""
    trajectory = Trajectory(name=account.name)
    for step in steps:
        recorded = TrajectoryStep(
            action=step.action,
            symbol=step.symbol,
            quantity=step.quantity,
            rationale=step.rationale,
        )
        try:
            if step.action == "buy":
                account.buy_shares(step.symbol, step.quantity, step.rationale)
            elif step.action == "sell":
                account.sell_shares(step.symbol, step.quantity, step.rationale)
            else:
                raise ValueError(f"未知动作: {step.action}")
        except Exception as exc:
            recorded.ok = False
            recorded.error = str(exc)
        trajectory.record(recorded)
    return trajectory


def assert_trajectory(actual: Trajectory, expected_ok: list[bool]) -> None:
    """断言回放轨迹的成败序列与预期一致。"""
    actual_ok = [step.ok for step in actual.steps]
    if actual_ok != expected_ok:
        details = [
            f"{step.action}:{step.ok}:{step.error}"
            for step in actual.steps
        ]
        raise AssertionError(f"轨迹不符合预期: {details}")
