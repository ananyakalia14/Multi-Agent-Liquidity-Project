from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TWO_DP = Decimal("0.01")


def _money(val: Decimal | float | str) -> Decimal:
    return Decimal(str(val)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


SCENARIO_CATALOG: list[dict[str, Any]] = [
    {
        "scenario_id": "normal_liquidity",
        "title": "Normal Liquidity",
        "opening_balance": Decimal("100000000.00"),
        "expected_inflows": Decimal("25000000.00"),
        "expected_outflows": Decimal("15000000.00"),
        "stress_outflow": Decimal("10000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "normal",
        "expected_trigger_wf3": False,
        "expected_feasible": True,
        "expected_decision": "pending",
        "unavailable_source_ids": [],
    },
    {
        "scenario_id": "withdrawal_spike",
        "title": "Unexpected Withdrawal Spike",
        "opening_balance": Decimal("100000000.00"),
        "expected_inflows": Decimal("20000000.00"),
        "expected_outflows": Decimal("15000000.00"),
        "stress_outflow": Decimal("40000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "pending",
        "unavailable_source_ids": [],
    },
    {
        "scenario_id": "delayed_inflows",
        "title": "Delayed Incoming Payments",
        "opening_balance": Decimal("95000000.00"),
        "expected_inflows": Decimal("5000000.00"),
        "expected_outflows": Decimal("18000000.00"),
        "stress_outflow": Decimal("12000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("92000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "pending",
        "unavailable_source_ids": [],
    },
    {
        "scenario_id": "increased_settlement_obligations",
        "title": "Increased Settlement Obligations",
        "opening_balance": Decimal("102000000.00"),
        "expected_inflows": Decimal("22000000.00"),
        "expected_outflows": Decimal("34000000.00"),
        "stress_outflow": Decimal("18000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "pending",
        "unavailable_source_ids": [],
    },
    {
        "scenario_id": "funding_source_unavailable",
        "title": "Primary Funding Source Unavailable",
        "opening_balance": Decimal("100000000.00"),
        "expected_inflows": Decimal("20000000.00"),
        "expected_outflows": Decimal("15000000.00"),
        "stress_outflow": Decimal("35000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "pending",
        "unavailable_source_ids": ["SRC-DEMO-REPO-01"],
    },
    {
        "scenario_id": "insufficient_funding",
        "title": "Insufficient Available Funding",
        "opening_balance": Decimal("85000000.00"),
        "expected_inflows": Decimal("10000000.00"),
        "expected_outflows": Decimal("25000000.00"),
        "stress_outflow": Decimal("45000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": False,
        "expected_decision": "pending",
        "unavailable_source_ids": ["SRC-DEMO-REPO-01", "SRC-DEMO-CB-02"],
    },
    {
        "scenario_id": "approval_rejected",
        "title": "Treasury Approval Rejected",
        "opening_balance": Decimal("100000000.00"),
        "expected_inflows": Decimal("20000000.00"),
        "expected_outflows": Decimal("15000000.00"),
        "stress_outflow": Decimal("35000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "rejected",
        "unavailable_source_ids": [],
    },
    {
        "scenario_id": "approval_granted",
        "title": "Treasury Approval Granted (Simulation Only)",
        "opening_balance": Decimal("100000000.00"),
        "expected_inflows": Decimal("25000000.00"),
        "expected_outflows": Decimal("15000000.00"),
        "stress_outflow": Decimal("40000000.00"),
        "minimum_buffer": Decimal("80000000.00"),
        "moderate_buffer": Decimal("95000000.00"),
        "expected_risk_level": "high",
        "expected_trigger_wf3": True,
        "expected_feasible": True,
        "expected_decision": "approved",
        "unavailable_source_ids": [],
    },
]


@dataclass
class SyntheticDataset:
    seed: int
    entity_id: str
    as_of_date: date
    history_days: int
    entities: list[dict[str, Any]] = field(default_factory=list)
    bank_accounts: list[dict[str, Any]] = field(default_factory=list)
    funding_sources: list[dict[str, Any]] = field(default_factory=list)
    collateral_records: list[dict[str, Any]] = field(default_factory=list)
    financial_transactions: list[dict[str, Any]] = field(default_factory=list)
    liquidity_positions: list[dict[str, Any]] = field(default_factory=list)
    scenarios: list[dict[str, Any]] = field(default_factory=list)


def generate_synthetic_dataset(
    *,
    seed: int = 42,
    entity_id: str = "BANK-DEMO-001",
    as_of_date: date = date(2026, 12, 26),
    history_days: int = 90,
) -> SyntheticDataset:
    """Generate a reproducible, mathematically consistent synthetic banking dataset.

    All records are strictly tagged `is_synthetic=True`.
    Uses only Decimal arithmetic for monetary balances and cash flows.
    """
    rng = random.Random(seed)
    ds = SyntheticDataset(
        seed=seed,
        entity_id=entity_id,
        as_of_date=as_of_date,
        history_days=history_days,
    )

    # 1. Entity
    ds.entities.append(
        {
            "entity_id": entity_id,
            "name": "LiquidityOS Synthetic Demo Bank",
            "base_currency": "USD",
            "entity_type": "synthetic_bank",
            "country_code": "US",
            "is_synthetic": True,
        }
    )

    # 2. Bank Accounts (sum opening_balance = 100,000,000.00)
    accounts = [
        {
            "account_id": "ACC-DEMO-NOSTRO-01",
            "entity_id": entity_id,
            "account_number": "SYN-0001-NOSTRO",
            "account_name": "Synthetic Primary Nostro Account",
            "account_type": "nostro",
            "currency": "USD",
            "opening_balance": _money("55000000.00"),
            "current_balance": _money("55000000.00"),
            "status": "active",
            "is_synthetic": True,
        },
        {
            "account_id": "ACC-DEMO-RESERVE-02",
            "entity_id": entity_id,
            "account_number": "SYN-0002-RESERVE",
            "account_name": "Synthetic Central Reserve Account",
            "account_type": "reserve",
            "currency": "USD",
            "opening_balance": _money("30000000.00"),
            "current_balance": _money("30000000.00"),
            "status": "active",
            "is_synthetic": True,
        },
        {
            "account_id": "ACC-DEMO-SETTLE-03",
            "entity_id": entity_id,
            "account_number": "SYN-0003-SETTLE",
            "account_name": "Synthetic Clearing Settlement Account",
            "account_type": "settlement",
            "currency": "USD",
            "opening_balance": _money("15000000.00"),
            "current_balance": _money("15000000.00"),
            "status": "active",
            "is_synthetic": True,
        },
    ]
    ds.bank_accounts.extend(accounts)

    # 3. Funding Sources (total capacity = 45,000,000.00)
    ds.funding_sources.extend(
        [
            {
                "source_id": "SRC-DEMO-REPO-01",
                "entity_id": entity_id,
                "source_name": "Synthetic Overnight Repo Facility",
                "source_type": "repo",
                "currency": "USD",
                "capacity": _money("18000000.00"),
                "min_draw_amount": _money("500000.00"),
                "unit_cost": Decimal("0.042500"),
                "maturity_days": 1,
                "settlement_lag_days": 0,
                "counterparty": "Synthetic Clearing House A",
                "counterparty_limit": _money("20000000.00"),
                "requires_collateral": True,
                "is_available": True,
                "is_synthetic": True,
            },
            {
                "source_id": "SRC-DEMO-CB-02",
                "entity_id": entity_id,
                "source_name": "Synthetic Central Bank Standing Facility",
                "source_type": "central_bank",
                "currency": "USD",
                "capacity": _money("15000000.00"),
                "min_draw_amount": _money("1000000.00"),
                "unit_cost": Decimal("0.055000"),
                "maturity_days": 7,
                "settlement_lag_days": 0,
                "counterparty": "Synthetic Monetary Authority",
                "counterparty_limit": _money("15000000.00"),
                "requires_collateral": True,
                "is_available": True,
                "is_synthetic": True,
            },
            {
                "source_id": "SRC-DEMO-IB-03",
                "entity_id": entity_id,
                "source_name": "Synthetic Interbank Call Line",
                "source_type": "interbank",
                "currency": "USD",
                "capacity": _money("12000000.00"),
                "min_draw_amount": _money("250000.00"),
                "unit_cost": Decimal("0.068000"),
                "maturity_days": 3,
                "settlement_lag_days": 0,
                "counterparty": "Synthetic Peer Bank B",
                "counterparty_limit": _money("15000000.00"),
                "requires_collateral": False,
                "is_available": True,
                "is_synthetic": True,
            },
        ]
    )

    # 4. Collateral Records (eligible_value = market_value * (1 - haircut_pct/100))
    raw_collateral = [
        ("COL-DEMO-UST-01", "SRC-DEMO-REPO-01", "SYN-UST-2Y", "government_bond", "25000000.00", "2.0000"),
        ("COL-DEMO-UST-02", "SRC-DEMO-CB-02", "SYN-UST-10Y", "government_bond", "20000000.00", "5.0000"),
        ("COL-DEMO-CORP-03", None, "SYN-IG-CORP-A", "corporate_bond", "10000000.00", "15.0000"),
    ]
    for cid, sid, code, atype, mkt, hct in raw_collateral:
        market_val = _money(mkt)
        haircut = Decimal(hct)
        eligible_val = _money(market_val * (Decimal("1") - haircut / Decimal("100")))
        ds.collateral_records.append(
            {
                "collateral_id": cid,
                "entity_id": entity_id,
                "source_id": sid,
                "asset_code": code,
                "asset_type": atype,
                "currency": "USD",
                "market_value": market_val,
                "haircut_pct": haircut,
                "eligible_value": eligible_val,
                "is_eligible": True,
                "is_synthetic": True,
            }
        )

    # 5. Historical Daily Time-Series (transactions + daily liquidity positions)
    start_date = as_of_date - timedelta(days=history_days - 1)
    running_balance = _money("90000000.00")
    txn_counter = 1

    # Inject deterministic anomaly days for future Isolation Forest validation.
    anomaly_days = {
        25: ("withdrawal_spike", _money("18000000.00")),
        52: ("inflow_drop", _money("4000000.00")),
        74: ("settlement_spike", _money("15000000.00")),
    }

    for day_idx in range(history_days):
        cur_date = start_date + timedelta(days=day_idx)
        weekday = cur_date.weekday()
        seasonal_factor = Decimal("1.10") if weekday in (0, 4) else Decimal("1.00")
        base_inflow = _money(Decimal(str(rng.uniform(16000000, 22000000))) * seasonal_factor)
        base_outflow = _money(Decimal(str(rng.uniform(15500000, 21500000))) * seasonal_factor)
        is_anomaly = day_idx in anomaly_days
        anomaly_tag = anomaly_days[day_idx][0] if is_anomaly else None

        if anomaly_tag == "withdrawal_spike":
            base_outflow = _money(base_outflow + anomaly_days[day_idx][1])
        elif anomaly_tag == "inflow_drop":
            base_inflow = anomaly_days[day_idx][1]
        elif anomaly_tag == "settlement_spike":
            base_outflow = _money(base_outflow + anomaly_days[day_idx][1])

        inflow_a = _money(base_inflow * Decimal("0.60"))
        inflow_b = _money(base_inflow - inflow_a)
        outflow_a = _money(base_outflow * Decimal("0.55"))
        outflow_b = _money(base_outflow - outflow_a)

        daily_txns = [
            ("ACC-DEMO-NOSTRO-01", "inflow", inflow_a, "customer_receipts", "Synthetic Corp Client"),
            ("ACC-DEMO-RESERVE-02", "inflow", inflow_b, "interbank_inflow", "Synthetic Peer Bank"),
            ("ACC-DEMO-NOSTRO-01", "outflow", outflow_a, "customer_withdrawals", "Synthetic Retail Pool"),
            ("ACC-DEMO-SETTLE-03", "outflow", outflow_b, "clearing_settlement", "Synthetic Clearing House"),
        ]
        for acc_id, direction, amount, category, counterparty in daily_txns:
            ds.financial_transactions.append(
                {
                    "transaction_id": f"TXN-SYN-{txn_counter:06d}",
                    "entity_id": entity_id,
                    "account_id": acc_id,
                    "direction": direction,
                    "amount": amount,
                    "currency": "USD",
                    "category": category,
                    "counterparty": counterparty,
                    "value_date": cur_date,
                    "settlement_status": "settled",
                    "is_expected": False,
                    "is_anomaly_injected": is_anomaly,
                    "scenario_tag": anomaly_tag or "historical_baseline",
                    "metadata_json": {"seed": seed, "synthetic": True},
                    "is_synthetic": True,
                }
            )
            txn_counter += 1

        total_in = inflow_a + inflow_b
        total_out = outflow_a + outflow_b
        net_flow = total_in - total_out
        closing = running_balance + net_flow

        ds.liquidity_positions.append(
            {
                "position_id": f"POS-SYN-{cur_date.strftime('%Y%m%d')}",
                "entity_id": entity_id,
                "account_id": None,
                "run_id": None,
                "as_of_date": cur_date,
                "currency": "USD",
                "opening_balance": running_balance,
                "total_inflows": total_in,
                "total_outflows": total_out,
                "net_flow": net_flow,
                "closing_balance": closing,
                "data_quality_status": "verified",
                "scenario_tag": anomaly_tag or "historical_baseline",
                "is_synthetic": True,
            }
        )
        running_balance = closing

    # Align final current_balance on primary account proportionally? Keep account balances
    # internally consistent with opening balances + historical closing delta on last day.
    delta = running_balance - _money("100000000.00")
    ds.bank_accounts[0]["current_balance"] = _money(ds.bank_accounts[0]["opening_balance"] + delta)

    # 6. Eight Mathematically Consistent Scenarios
    for sc in SCENARIO_CATALOG:
        net = _money(sc["expected_inflows"] - sc["expected_outflows"])
        closing = _money(sc["opening_balance"] + net)
        stressed = _money(closing - sc["stress_outflow"])
        shortfall = _money(max(Decimal("0.00"), sc["minimum_buffer"] - stressed))
        level = (
            "high"
            if stressed < sc["minimum_buffer"]
            else ("moderate" if stressed < sc["moderate_buffer"] else "normal")
        )
        available_cap = sum(
            (
                src["capacity"]
                for src in ds.funding_sources
                if src["source_id"] not in sc["unavailable_source_ids"]
            ),
            start=Decimal("0.00"),
        )
        unmet = _money(max(Decimal("0.00"), shortfall - available_cap))
        ds.scenarios.append(
            {
                **sc,
                "entity_id": entity_id,
                "net_projected_flow": net,
                "projected_closing_balance": closing,
                "stressed_balance": stressed,
                "shortfall": shortfall,
                "computed_risk_level": level,
                "computed_trigger_wf3": level == "high",
                "available_funding_capacity": _money(available_cap),
                "computed_unmet": unmet,
                "computed_feasible": unmet == Decimal("0.00"),
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    return ds
