from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

TWO_DP = Decimal("0.01")
SIX_DP = Decimal("0.000001")


def _q2(val: Decimal | str | float | int) -> Decimal:
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _q6(val: Decimal | str | float | int) -> Decimal:
    return Decimal(str(val)).quantize(SIX_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FundingOption:
    source_id: str
    capacity: Decimal
    unit_cost: Decimal
    currency: str = "USD"
    min_draw_amount: Decimal = Decimal("0.00")
    maturity_days: int = 1
    settlement_lag_days: int = 0
    counterparty: str | None = None
    counterparty_limit: Decimal | None = None
    requires_collateral: bool = False
    eligible_collateral_value: Decimal = Decimal("0.00")
    is_available: bool = True


@dataclass
class AllocationResult:
    solver_method: str
    currency: str
    required_funding: Decimal
    allocations: list[dict[str, Any]]
    total_allocated: Decimal
    unmet_requirement: Decimal
    total_estimated_cost: Decimal
    feasible: bool
    escalation_required: bool
    collateral_constraints_status: str
    constraints_validated: dict[str, bool] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    simulation_only: bool = True
    approval_required: bool = True


def _validate_allocations_decimal(
    allocs: list[dict[str, Any]],
    required: Decimal,
    options_by_id: dict[str, FundingOption],
) -> tuple[Decimal, Decimal, Decimal]:
    """Independently verify solver allocations strictly using Decimal arithmetic."""
    total_allocated = Decimal("0.00")
    total_cost = Decimal("0.00")
    for item in allocs:
        src = options_by_id[item["source_id"]]
        amt = _q2(item["amount"])
        if amt < Decimal("0.00"):
            raise ValueError(f"Negative allocation for source '{src.source_id}'.")
        if amt > src.capacity:
            raise ValueError(
                f"Allocation {amt} exceeds capacity {src.capacity} for '{src.source_id}'."
            )
        if amt > Decimal("0.00") and src.min_draw_amount > Decimal("0.00") and amt < src.min_draw_amount:
            raise ValueError(
                f"Allocation {amt} is below min_draw_amount {src.min_draw_amount} for '{src.source_id}'."
            )
        total_allocated += amt
        total_cost += _q2(amt * src.unit_cost)
    unmet = _q2(max(Decimal("0.00"), required - total_allocated))
    return _q2(total_allocated), unmet, _q2(total_cost)


def solve_greedy_baseline(
    *,
    required_funding: Decimal,
    options: list[FundingOption],
    currency: str = "USD",
) -> AllocationResult:
    """Preserved Decimal greedy least-unit-cost baseline allocator (for comparison)."""
    req = _q2(required_funding)
    cur = currency.upper()
    eligible = [o for o in options if o.is_available and o.currency.upper() == cur and o.capacity > 0]
    eligible.sort(key=lambda o: (o.unit_cost, o.source_id))
    by_id = {o.source_id: o for o in options}

    remaining = req
    allocs: list[dict[str, Any]] = []
    for o in eligible:
        take = min(remaining, o.capacity)
        if take > 0:
            allocs.append(
                {
                    "source_id": o.source_id,
                    "amount": str(_q2(take)),
                    "unit_cost": str(_q6(o.unit_cost)),
                    "currency": cur,
                }
            )
            remaining = _q2(remaining - take)

    total_alloc, unmet, total_cost = _validate_allocations_decimal(allocs, req, {
        k: FundingOption(
            source_id=v.source_id,
            capacity=v.capacity,
            unit_cost=v.unit_cost,
            currency=v.currency,
            min_draw_amount=Decimal("0.00"),  # baseline ignores min_draw
            is_available=v.is_available,
        )
        for k, v in by_id.items()
    })

    warnings = []
    if len(eligible) < len(options):
        warnings.append(
            f"{len(options) - len(eligible)} source(s) excluded due to unavailability, zero capacity, or currency mismatch."
        )
    if unmet > 0:
        warnings.append(f"Greedy baseline left unmet funding requirement of {unmet} {cur}.")

    return AllocationResult(
        solver_method="greedy_baseline",
        currency=cur,
        required_funding=req,
        allocations=allocs,
        total_allocated=total_alloc,
        unmet_requirement=unmet,
        total_estimated_cost=total_cost,
        feasible=(unmet == Decimal("0.00")),
        escalation_required=(unmet > Decimal("0.00")),
        collateral_constraints_status="not_evaluated",
        constraints_validated={
            "capacity": True,
            "currency_compatibility": True,
            "minimum_draw": False,
            "collateral_haircuts": False,
            "counterparty_limits": False,
            "settlement_lag": False,
        },
        warnings=warnings,
    )


def solve_constrained_milp(
    *,
    required_funding: Decimal,
    options: list[FundingOption],
    currency: str = "USD",
    max_settlement_lag_days: int | None = None,
    min_maturity_days: int | None = None,
    evaluate_collateral: bool = True,
) -> AllocationResult:
    """Cost-minimising MILP funding & collateral optimiser using scipy.optimize.milp.

    Variables per eligible source i = 0..m-1:
      - x_i: continuous funding draw amount in [0, effective_cap_i]
      - y_i: binary activation flag in {0, 1} enforcing min_draw_i * y_i <= x_i <= eff_cap_i * y_i
    Plus optional shortfall slack s >= 0 with large penalty M so infeasible shortages are
    explicitly quantified rather than failing silently.
    """
    req = _q2(required_funding)
    cur = currency.upper()
    warnings: list[str] = []

    if req == Decimal("0.00"):
        return AllocationResult(
            solver_method="scipy_milp",
            currency=cur,
            required_funding=req,
            allocations=[],
            total_allocated=Decimal("0.00"),
            unmet_requirement=Decimal("0.00"),
            total_estimated_cost=Decimal("0.00"),
            feasible=True,
            escalation_required=False,
            collateral_constraints_status="evaluated" if evaluate_collateral else "not_evaluated",
            constraints_validated={"all": True},
        )

    # Filter sources honestly (never invent capacity or collateral eligibility)
    eligible: list[tuple[FundingOption, Decimal]] = []
    any_collateral_provided = False
    for o in options:
        if not o.is_available:
            warnings.append(f"Excluded '{o.source_id}': marked unavailable.")
            continue
        if o.currency.upper() != cur:
            warnings.append(f"Excluded '{o.source_id}': currency '{o.currency}' != '{cur}'.")
            continue
        if max_settlement_lag_days is not None and o.settlement_lag_days > max_settlement_lag_days:
            warnings.append(
                f"Excluded '{o.source_id}': settlement_lag_days={o.settlement_lag_days} > {max_settlement_lag_days}."
            )
            continue
        if min_maturity_days is not None and o.maturity_days < min_maturity_days:
            warnings.append(
                f"Excluded '{o.source_id}': maturity_days={o.maturity_days} < {min_maturity_days}."
            )
            continue

        eff_cap = _q2(o.capacity)
        if evaluate_collateral and o.requires_collateral:
            any_collateral_provided = True
            eff_cap = _q2(min(eff_cap, max(Decimal("0.00"), o.eligible_collateral_value)))
            if eff_cap < o.capacity:
                warnings.append(
                    f"Collateral cap applied to '{o.source_id}': {o.capacity} -> {eff_cap}."
                )
        if eff_cap <= Decimal("0.00") or (o.min_draw_amount > eff_cap):
            warnings.append(
                f"Excluded '{o.source_id}': effective capacity {eff_cap} cannot satisfy min_draw {o.min_draw_amount}."
            )
            continue
        eligible.append((o, eff_cap))

    collateral_status = (
        "evaluated"
        if (evaluate_collateral and any_collateral_provided)
        else "not_evaluated"
    )

    if not eligible:
        warnings.append(f"No eligible funding sources available for {req} {cur}.")
        return AllocationResult(
            solver_method="scipy_milp",
            currency=cur,
            required_funding=req,
            allocations=[],
            total_allocated=Decimal("0.00"),
            unmet_requirement=req,
            total_estimated_cost=Decimal("0.00"),
            feasible=False,
            escalation_required=True,
            collateral_constraints_status=collateral_status,
            constraints_validated={
                "capacity": True,
                "currency_compatibility": True,
                "minimum_draw": True,
                "collateral_haircuts": evaluate_collateral,
                "counterparty_limits": True,
                "settlement_lag": max_settlement_lag_days is not None,
            },
            warnings=warnings,
        )

    m = len(eligible)
    # Variable layout: [x_0..x_{m-1}, y_0..y_{m-1}, shortfall_slack]
    n_vars = 2 * m + 1
    slack_idx = 2 * m

    max_cost = max((float(o.unit_cost) for o, _ in eligible), default=0.0)
    penalty = max(10.0, max_cost * 1000.0 + 10.0)

    c = np.zeros(n_vars, dtype=float)
    for i, (o, _) in enumerate(eligible):
        c[i] = float(o.unit_cost)
    c[slack_idx] = penalty

    integrality = np.zeros(n_vars, dtype=int)
    integrality[m : 2 * m] = 1  # y_i binary

    lb = np.zeros(n_vars, dtype=float)
    ub = np.zeros(n_vars, dtype=float)
    for i, (_, eff_cap) in enumerate(eligible):
        ub[i] = float(eff_cap)
        ub[m + i] = 1.0
    ub[slack_idx] = float(req)

    A_rows: list[np.ndarray] = []
    con_lb: list[float] = []
    con_ub: list[float] = []

    # 1. Demand satisfaction: sum(x_i) + slack == req
    row_demand = np.zeros(n_vars, dtype=float)
    row_demand[:m] = 1.0
    row_demand[slack_idx] = 1.0
    A_rows.append(row_demand)
    con_lb.append(float(req))
    con_ub.append(float(req))

    # 2. Semi-continuous links: min_draw_i * y_i <= x_i <= eff_cap_i * y_i
    for i, (o, eff_cap) in enumerate(eligible):
        row_lo = np.zeros(n_vars, dtype=float)
        row_lo[i] = 1.0
        row_lo[m + i] = -float(o.min_draw_amount)
        A_rows.append(row_lo)
        con_lb.append(0.0)
        con_ub.append(np.inf)

        row_hi = np.zeros(n_vars, dtype=float)
        row_hi[i] = 1.0
        row_hi[m + i] = -float(eff_cap)
        A_rows.append(row_hi)
        con_lb.append(-np.inf)
        con_ub.append(0.0)

    # 3. Counterparty exposure limits (grouped by counterparty name)
    cp_groups: dict[str, tuple[list[int], Decimal]] = {}
    for i, (o, _) in enumerate(eligible):
        if o.counterparty and o.counterparty_limit is not None:
            idxs, lim = cp_groups.get(o.counterparty, ([], o.counterparty_limit))
            idxs.append(i)
            cp_groups[o.counterparty] = (idxs, min(lim, o.counterparty_limit))

    for idxs, lim in cp_groups.values():
        row_cp = np.zeros(n_vars, dtype=float)
        for i in idxs:
            row_cp[i] = 1.0
        A_rows.append(row_cp)
        con_lb.append(-np.inf)
        con_ub.append(float(lim))

    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(np.vstack(A_rows), con_lb, con_ub),
    )
    if not res.success or res.x is None:
        warnings.append(f"MILP solver did not converge: {res.message}")
        return AllocationResult(
            solver_method="scipy_milp",
            currency=cur,
            required_funding=req,
            allocations=[],
            total_allocated=Decimal("0.00"),
            unmet_requirement=req,
            total_estimated_cost=Decimal("0.00"),
            feasible=False,
            escalation_required=True,
            collateral_constraints_status=collateral_status,
            constraints_validated={"solver_converged": False},
            warnings=warnings,
        )

    allocs: list[dict[str, Any]] = []
    by_id: dict[str, FundingOption] = {}
    for i, (o, eff_cap) in enumerate(eligible):
        amt = _q2(res.x[i])
        by_id[o.source_id] = FundingOption(
            source_id=o.source_id,
            capacity=eff_cap,
            unit_cost=o.unit_cost,
            currency=o.currency,
            min_draw_amount=o.min_draw_amount,
            maturity_days=o.maturity_days,
            settlement_lag_days=o.settlement_lag_days,
            counterparty=o.counterparty,
            counterparty_limit=o.counterparty_limit,
            requires_collateral=o.requires_collateral,
            eligible_collateral_value=o.eligible_collateral_value,
            is_available=o.is_available,
        )
        if amt > Decimal("0.00"):
            allocs.append(
                {
                    "source_id": o.source_id,
                    "amount": str(amt),
                    "unit_cost": str(_q6(o.unit_cost)),
                    "currency": cur,
                }
            )

    total_alloc, unmet, total_cost = _validate_allocations_decimal(allocs, req, by_id)
    feasible = unmet == Decimal("0.00")
    if not feasible:
        warnings.append(f"Insufficient eligible funding; unmet requirement = {unmet} {cur}.")

    return AllocationResult(
        solver_method="scipy_milp",
        currency=cur,
        required_funding=req,
        allocations=allocs,
        total_allocated=total_alloc,
        unmet_requirement=unmet,
        total_estimated_cost=total_cost,
        feasible=feasible,
        escalation_required=not feasible,
        collateral_constraints_status=collateral_status,
        constraints_validated={
            "capacity": True,
            "currency_compatibility": True,
            "minimum_draw": True,
            "collateral_haircuts": evaluate_collateral and any_collateral_provided,
            "counterparty_limits": bool(cp_groups),
            "settlement_lag": max_settlement_lag_days is not None,
        },
        warnings=warnings,
    )
