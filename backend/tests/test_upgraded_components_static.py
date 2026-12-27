from __future__ import annotations

import ast
import importlib.util
import json
import sys
import types
from decimal import Decimal
from pathlib import Path

COMPONENTS_DIR = Path(__file__).resolve().parents[2] / "agentiqx_components"
COMPONENT_FILES = [
    "envelope_validator.py",
    "wf1_liquidity_position_calculator.py",
    "wf2_stress_scenario_calculator.py",
    "wf3_funding_allocation.py",
    "wf4_treasury_action_simulator.py",
    "chat_ollama_component.py",
]


def _install_agentiqx_stubs() -> None:
    """Install minimal in-memory stubs so upgraded AgentiQX components can be unit-tested."""
    class _StubComponent:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class _StubLCModelComponent(_StubComponent):
        _base_inputs: list = []

    class _StubData:
        def __init__(self, data=None):
            self.data = data

    class _StubMessage:
        def __init__(self, text=""):
            self.text = text

    class _StubIO:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class _StubRangeSpec:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class _StubLogger:
        def warning(self, *_args, **_kwargs):
            pass

        def info(self, *_args, **_kwargs):
            pass

    modules = {
        "agentiqx": types.ModuleType("agentiqx"),
        "agentiqx.custom": types.ModuleType("agentiqx.custom"),
        "agentiqx.custom.custom_component": types.ModuleType("agentiqx.custom.custom_component"),
        "agentiqx.custom.custom_component.component": types.ModuleType("agentiqx.custom.custom_component.component"),
        "agentiqx.io": types.ModuleType("agentiqx.io"),
        "agentiqx.schema": types.ModuleType("agentiqx.schema"),
        "agentiqx.schema.data": types.ModuleType("agentiqx.schema.data"),
        "agentiqx.schema.message": types.ModuleType("agentiqx.schema.message"),
        "agentiqx.base": types.ModuleType("agentiqx.base"),
        "agentiqx.base.models": types.ModuleType("agentiqx.base.models"),
        "agentiqx.base.models.model": types.ModuleType("agentiqx.base.models.model"),
        "agentiqx.field_typing": types.ModuleType("agentiqx.field_typing"),
        "agentiqx.field_typing.range_spec": types.ModuleType("agentiqx.field_typing.range_spec"),
        "agentiqx.logging": types.ModuleType("agentiqx.logging"),
        "langchain_ollama": types.ModuleType("langchain_ollama"),
    }
    modules["agentiqx.custom.custom_component.component"].Component = _StubComponent
    modules["agentiqx.io"].MessageTextInput = _StubIO
    modules["agentiqx.io"].Output = _StubIO
    modules["agentiqx.io"].BoolInput = _StubIO
    modules["agentiqx.io"].DictInput = _StubIO
    modules["agentiqx.io"].DropdownInput = _StubIO
    modules["agentiqx.io"].FloatInput = _StubIO
    modules["agentiqx.io"].IntInput = _StubIO
    modules["agentiqx.io"].SliderInput = _StubIO
    modules["agentiqx.schema.data"].Data = _StubData
    modules["agentiqx.schema.message"].Message = _StubMessage
    modules["agentiqx.base.models.model"].LCModelComponent = _StubLCModelComponent
    modules["agentiqx.field_typing.range_spec"].RangeSpec = _StubRangeSpec
    modules["agentiqx.logging"].logger = _StubLogger()
    modules["langchain_ollama"].ChatOllama = lambda **kwargs: kwargs

    for name, mod in modules.items():
        sys.modules.setdefault(name, mod)


def _load_module(filename: str):
    _install_agentiqx_stubs()
    path = COMPONENTS_DIR / filename
    spec = importlib.util.spec_from_file_location(f"upgraded_{path.stem}", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_unique_component_names_and_valid_syntax() -> None:
    classes: set[str] = set()
    reg_names: set[str] = set()
    display_names: set[str] = set()

    for fname in COMPONENT_FILES:
        src = (COMPONENTS_DIR / fname).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=fname)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                assert node.name not in classes, f"Duplicate class name: {node.name}"
                classes.add(node.name)
                for stmt in node.body:
                    if isinstance(stmt, ast.Assign):
                        for t in stmt.targets:
                            if isinstance(t, ast.Name) and t.id == "name":
                                val = ast.literal_eval(stmt.value)
                                assert val not in ("CustomComponent", "OllamaModel")
                                assert val not in reg_names, f"Duplicate reg name: {val}"
                                reg_names.add(val)
                            if isinstance(t, ast.Name) and t.id == "display_name":
                                val = ast.literal_eval(stmt.value)
                                assert val not in display_names, f"Duplicate display_name: {val}"
                                display_names.add(val)

    assert len(classes) == 6
    assert len(reg_names) == 6
    assert len(display_names) == 6


def test_envelope_validator_and_wf1_to_wf4_deterministic_parity() -> None:
    ev_mod = _load_module("envelope_validator.py")
    ev = ev_mod.LiquidityOSEnvelopeValidator(
        input_value=json.dumps(
            {
                "run_id": "RUN-1",
                "workflow_id": "wf1",
                "event_type": "liquidity_analysis_requested",
                "timestamp": "2026-12-27T00:00:00Z",
                "entity_id": "BANK-DEMO-001",
                "payload": {},
                "metadata": {"source": "liquidityos_backend", "version": "1.0"},
            }
        )
    )
    assert ev.build_output().data["status"] == "success"
    assert ev.build_route_key().text == "wf1"

    wf1_mod = _load_module("wf1_liquidity_position_calculator.py")
    wf1 = wf1_mod.LiquidityOSWF1PositionCalculator(
        input_value=json.dumps(
            {
                "run_id": "RUN-WF1-TEST-001",
                "entity_id": "BANK-DEMO-001",
                "payload": {
                    "opening_balance": "100000000.00",
                    "expected_inflows": "25000000.00",
                    "expected_outflows": "15000000.00",
                },
                "metadata": {"source": "liquidityos_backend", "version": "1.0"},
            }
        )
    )
    r1 = wf1.build_output().data
    assert r1["status"] == "success"
    assert Decimal(r1["result"]["net_projected_flow"]) == Decimal("10000000.00")
    assert Decimal(r1["result"]["projected_closing_balance"]) == Decimal("110000000.00")

    wf2_mod = _load_module("wf2_stress_scenario_calculator.py")
    wf2 = wf2_mod.LiquidityOSWF2StressCalculator(
        input_value=json.dumps(
            {
                "run_id": "RUN-1",
                "entity_id": "BANK-DEMO-001",
                "payload": {
                    "projected_closing_balance": "110000000.00",
                    "stress_outflow": "40000000.00",
                    "minimum_buffer": "80000000.00",
                    "moderate_buffer": "95000000.00",
                },
            }
        )
    )
    r2 = wf2.build_output().data
    assert r2["status"] == "success"
    assert r2["result"]["risk_level"] == "high"
    assert Decimal(r2["result"]["shortfall"]) == Decimal("10000000.00")
    assert r2["result"]["trigger_wf3"] is True

    wf3_mod = _load_module("wf3_funding_allocation.py")
    wf3 = wf3_mod.LiquidityOSWF3FundingAllocator(
        input_value=json.dumps(
            {
                "run_id": "RUN-1",
                "entity_id": "BANK-DEMO-001",
                "payload": {
                    "shortfall": "10000000.00",
                    "sources": [
                        {"source_id": "SRC-B", "capacity": "8000000.00", "unit_cost": "0.06"},
                        {"source_id": "SRC-A", "capacity": "6000000.00", "unit_cost": "0.04"},
                    ],
                },
            }
        )
    )
    r3 = wf3.build_output().data
    assert r3["status"] == "success"
    assert r3["result"]["feasible"] is True
    assert r3["result"]["collateral_constraints_status"] == "not_evaluated"
    assert r3["result"]["allocation"][0]["source_id"] == "SRC-A"
    assert Decimal(r3["result"]["total_cost"]) == Decimal("480000.00")

    wf4_mod = _load_module("wf4_treasury_action_simulator.py")
    wf4 = wf4_mod.LiquidityOSWF4ActionSimulator(
        input_value=json.dumps(
            {
                "run_id": "RUN-1",
                "entity_id": "BANK-DEMO-001",
                "payload": {
                    "decision": "approved",
                    "approval_ref": "APR-001",
                    "approved_by": "treasury_approver",
                    "allocation": r3["result"]["allocation"],
                },
            }
        )
    )
    r4 = wf4.build_output().data
    assert r4["status"] == "success"
    assert r4["result"]["state"] == "simulated"
    assert r4["result"]["simulation_only"] is True
    assert r4["result"]["approval_verified"] is False
    assert r4["result"]["live_execution_permitted"] is False


def test_ollama_component_fixes() -> None:
    src = (COMPONENTS_DIR / "chat_ollama_component.py").read_text(encoding="utf-8")
    assert "import asyncio" not in src
    assert "URL_LIST" not in src
    assert "LanguageModel" not in src

    ol_mod = _load_module("chat_ollama_component.py")
    assert ol_mod.LiquidityOSChatOllamaComponent.normalize_url("localhost:11434") == "http://localhost:11434/"

    comp = ol_mod.LiquidityOSChatOllamaComponent(
        base_url="localhost:11434",
        model_name="llama3.2",
        temperature=None,
        format="json",
        metadata={"env": "dev"},
        mirostat="Disabled",
        mirostat_eta=None,
        mirostat_tau=None,
        num_ctx=4096,
        num_gpu=-1,
        num_thread=0,
        num_predict=256,
        repeat_last_n=64,
        repeat_penalty=1.1,
        tfs_z=1.0,
        timeout=30,
        top_k=40,
        top_p=0.9,
        keep_alive="15m",
        stop_tokens="END,STOP",
    )
    kwargs = comp.build_model()
    assert kwargs["base_url"] == "http://localhost:11434"
    assert kwargs["temperature"] == 0.1
    assert kwargs["format"] == "json"
    assert kwargs["num_predict"] == 256
    assert kwargs["keep_alive"] == "15m"
    assert kwargs["stop"] == ["END", "STOP"]
