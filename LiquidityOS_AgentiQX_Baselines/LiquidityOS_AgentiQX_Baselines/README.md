# LiquidityOS — AgentiQX Custom Component Baselines

This folder contains the six custom Python component source files supplied by the project owner in the conversation. They are packaged as **reference baselines**, not as upgraded or production-ready replacements.

## Files

| File | AgentiQX role |
|---|---|
| `envelope_validator.py` | Integration Foundation envelope validation, route key and validated envelope outputs |
| `wf1_liquidity_position_calculator.py` | WF1 deterministic liquidity position calculation |
| `wf2_stress_scenario_calculator.py` | WF2 deterministic stress scenario calculation |
| `wf3_funding_allocation.py` | WF3 greedy least-unit-cost funding allocation |
| `wf4_treasury_action_simulator.py` | WF4 approval-state validation and simulation-only treasury actions |
| `chat_ollama_component.py` | Custom Ollama language-model component |

## Important notes for Antigravity

1. Treat these files as read-only reference baselines during the initial inventory. Do not silently overwrite or refactor them.
2. The four financial components WF1–WF4 currently use the generic Python class and registration identifiers `CustomComponent` / `CustomComponent`. They may conflict if registered together under the same identifier. Propose unique names in a separate upgraded copy; do not alter these baseline files.
3. There is **no WF2-to-WF3 bridge component** in the current project. The schema transformation is an outstanding integration requirement. Do not invent a missing source file. Later, propose whether to implement the mapping in FastAPI or as a new AgentiQX component.
4. WF2 currently performs deterministic scenario arithmetic; it does not implement forecasting, anomaly detection or ML classification.
5. WF3 currently performs greedy allocation by ascending unit cost. It does not implement collateral constraints, maturity constraints or external funding integrations.
6. WF4 is simulation-only. Its `approval_verified` remains false and `live_execution_permitted` remains false. Preserve the live-execution block.
7. The Envelope Validator requires `run_id`, `workflow_id`, `event_type`, `timestamp`, `entity_id`, `payload` (object) and `metadata` (object). The first five must be non-empty strings.
8. The Ollama source includes a `keep_alive_flag` branch in `update_build_config`, but no corresponding `keep_alive_flag` input is declared in the provided source. Validate compatibility before changing it. Some declared settings are also not passed into `ChatOllama` in `build_model`.
9. The Ollama source imports `asyncio`, `URL_LIST` and `LanguageModel` although they are not used in the provided implementation. Do not remove them from this baseline; note them as cleanup candidates in a separate review.
10. These files depend on the installed AgentiQX framework and related packages. They are not expected to import or execute outside the AgentiQX runtime without those dependencies.
11. Do not include `.env` files, API keys, webhook secrets, database passwords or other credentials in this folder.
12. The Milestone 1 live WF1 integration test has already passed. Preserve it and avoid changing the passing backend integration contract during the read-only audit.

## Suggested next action

Copy this folder into the project's `agentiqx_components/` directory or point Antigravity to this folder as the authoritative source baseline. Ask Antigravity to inventory and validate these files without modifying them.
