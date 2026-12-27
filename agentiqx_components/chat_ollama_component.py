from typing import Any
from urllib.parse import urljoin

import httpx
from langchain_ollama import ChatOllama

from agentiqx.base.models.model import LCModelComponent
from agentiqx.field_typing.range_spec import RangeSpec
from agentiqx.io import (
    BoolInput,
    DictInput,
    DropdownInput,
    FloatInput,
    IntInput,
    MessageTextInput,
    SliderInput,
)
from agentiqx.logging import logger


HTTP_STATUS_OK = 200
REQUEST_TIMEOUT = 30.0


class LiquidityOSChatOllamaComponent(LCModelComponent):
    display_name = "LiquidityOS Ollama"
    description = "Uses configured Ollama AI models via /api/tags discovery without shadowing built-in Ollama."
    icon = "Ollama"
    name = "LiquidityOSOllamaModel"

    inputs = [
        MessageTextInput(
            name="base_url",
            display_name="Base URL",
            info="Endpoint of the Ollama API (e.g. http://localhost:11434).",
            value="",
        ),
        DropdownInput(
            name="model_name",
            display_name="Model Name",
            options=[],
            info="Select an installed Ollama model.",
            refresh_button=True,
            real_time_refresh=True,
        ),
        SliderInput(
            name="temperature",
            display_name="Temperature",
            value=0.1,
            range_spec=RangeSpec(min=0, max=1, step=0.01),
            advanced=True,
        ),
        MessageTextInput(
            name="format",
            display_name="Format",
            info="Specify the output format, e.g. json.",
            advanced=True,
        ),
        DictInput(
            name="metadata",
            display_name="Metadata",
            info="Metadata to add to the run trace.",
            advanced=True,
        ),
        DropdownInput(
            name="mirostat",
            display_name="Mirostat",
            options=["Disabled", "Mirostat", "Mirostat 2.0"],
            value="Disabled",
            advanced=True,
            real_time_refresh=True,
        ),
        FloatInput(name="mirostat_eta", display_name="Mirostat Eta", advanced=True),
        FloatInput(name="mirostat_tau", display_name="Mirostat Tau", advanced=True),
        IntInput(name="num_ctx", display_name="Context Window Size", value=8192, advanced=True),
        IntInput(name="num_gpu", display_name="Number of GPUs", value=-1, advanced=True),
        IntInput(name="num_thread", display_name="Number of Threads", value=0, advanced=True),
        IntInput(name="num_predict", display_name="Max Predict Tokens", value=512, advanced=True),
        IntInput(name="repeat_last_n", display_name="Repeat Last N", value=64, advanced=True),
        FloatInput(name="repeat_penalty", display_name="Repeat Penalty", value=1.1, advanced=True),
        FloatInput(name="tfs_z", display_name="TFS Z", value=1.0, advanced=True),
        IntInput(name="timeout", display_name="Timeout (seconds)", value=30, advanced=True),
        IntInput(name="top_k", display_name="Top K", value=40, advanced=True),
        FloatInput(name="top_p", display_name="Top P", value=0.9, advanced=True),
        DropdownInput(
            name="keep_alive_flag",
            display_name="Keep Alive Mode",
            options=["Custom", "Keep", "Immediately"],
            value="Custom",
            advanced=True,
            real_time_refresh=True,
        ),
        MessageTextInput(
            name="keep_alive",
            display_name="Keep Alive Duration",
            value="30m",
            advanced=True,
        ),
        MessageTextInput(name="stop_tokens", display_name="Stop Tokens (comma-separated)", advanced=True),
        MessageTextInput(name="system", display_name="System Prompt", advanced=True),
        BoolInput(
            name="tool_model_enabled",
            display_name="Tool Model Enabled",
            value=True,
            real_time_refresh=True,
        ),
        *LCModelComponent._base_inputs,
    ]

    @staticmethod
    def normalize_url(url: str) -> str:
        """Normalize the Ollama server URL, defaulting bare hosts to http://."""
        cleaned = url.strip().rstrip("/")
        if cleaned and not cleaned.startswith(("http://", "https://")):
            cleaned = "http://" + cleaned
        return cleaned + "/"

    async def is_valid_ollama_url(self, url: str) -> bool:
        """Check whether the Ollama /api/tags endpoint is reachable."""
        if not url or not url.strip():
            return False

        tags_url = urljoin(self.normalize_url(url), "api/tags")
        timeout = float(self.timeout) if getattr(self, "timeout", None) else REQUEST_TIMEOUT

        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                response = await client.get(tags_url, headers={"Accept": "application/json"})
                if response.status_code != HTTP_STATUS_OK:
                    logger.warning(f"Ollama URL returned HTTP {response.status_code}")
                    return False
                payload = response.json()
                return isinstance(payload.get("models"), list)
        except (httpx.RequestError, ValueError, TypeError) as exc:
            logger.warning(f"Ollama URL validation failed: {exc}")
            return False

    async def get_models(
        self,
        base_url_value: str,
        tool_model_enabled: bool | None = None,
    ) -> list[str]:
        """Retrieve installed model names directly from /api/tags."""
        if not base_url_value:
            return []

        tags_url = urljoin(self.normalize_url(base_url_value), "api/tags")
        timeout = float(self.timeout) if getattr(self, "timeout", None) else REQUEST_TIMEOUT

        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                response = await client.get(tags_url, headers={"Accept": "application/json"})
                response.raise_for_status()
                payload = response.json()
                model_names: list[str] = []

                for model in payload.get("models", []):
                    model_name = model.get("name") or model.get("model")
                    if not model_name:
                        continue
                    capabilities = model.get("capabilities", [])
                    if (
                        capabilities
                        and "embedding" in capabilities
                        and "completion" not in capabilities
                    ):
                        continue
                    if tool_model_enabled:
                        if not capabilities:
                            logger.warning(
                                f"Ollama model '{model_name}' does not advertise capabilities; "
                                "tool-calling support is unverified."
                            )
                        elif "tools" not in capabilities:
                            continue
                    model_names.append(model_name)

                logger.info(f"Ollama models discovered: {model_names}")
                return model_names
        except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
            logger.warning(f"Could not retrieve Ollama models: {exc}")
            return []

    async def update_build_config(
        self,
        build_config: dict,
        field_value: Any,
        field_name: str | None = None,
    ):
        if field_name == "mirostat":
            mirostat_eta = build_config.get("mirostat_eta")
            mirostat_tau = build_config.get("mirostat_tau")
            if mirostat_eta is not None and mirostat_tau is not None:
                if field_value == "Disabled":
                    mirostat_eta["advanced"] = True
                    mirostat_tau["advanced"] = True
                    mirostat_eta["value"] = None
                    mirostat_tau["value"] = None
                else:
                    mirostat_eta["advanced"] = False
                    mirostat_tau["advanced"] = False
                    if field_value == "Mirostat 2.0":
                        mirostat_eta["value"] = 0.2
                        mirostat_tau["value"] = 10
                    else:
                        mirostat_eta["value"] = 0.1
                        mirostat_tau["value"] = 5

        if field_name in {"base_url", "model_name", "tool_model_enabled"}:
            base_url_value = build_config["base_url"].get("value", "")
            if build_config["base_url"].get("load_from_db", False):
                base_url_value = await self.get_variables(base_url_value, "base_url")

            if await self.is_valid_ollama_url(base_url_value):
                tool_enabled = build_config["tool_model_enabled"].get("value", False)
                build_config["model_name"]["options"] = await self.get_models(
                    base_url_value,
                    tool_enabled,
                )
            else:
                build_config["model_name"]["options"] = []
                if base_url_value:
                    logger.warning("Ollama Base URL could not be validated.")

        if field_name == "keep_alive_flag" and "keep_alive" in build_config:
            if field_value == "Keep":
                build_config["keep_alive"]["value"] = "-1"
                build_config["keep_alive"]["advanced"] = True
            elif field_value == "Immediately":
                build_config["keep_alive"]["value"] = "0"
                build_config["keep_alive"]["advanced"] = True
            else:
                build_config["keep_alive"]["advanced"] = False

        return build_config

    def build_model(self):
        try:
            raw_base_url = self.base_url
            if not raw_base_url or not str(raw_base_url).strip():
                raise ValueError("Ollama Base URL is missing.")

            base_url = self.normalize_url(str(raw_base_url)).rstrip("/")

            if not self.model_name:
                raise ValueError("Please select an Ollama model.")

            def int_or_default(value, default):
                if value is None or str(value).strip() == "":
                    return default
                return int(value)

            def float_or_default(value, default):
                if value is None or str(value).strip() == "":
                    return default
                return float(value)

            mirostat_map = {"Disabled": 0, "Mirostat": 1, "Mirostat 2.0": 2}
            kwargs: dict[str, Any] = {
                "base_url": base_url,
                "model": self.model_name,
                "num_ctx": int_or_default(self.num_ctx, 8192),
                "num_gpu": int_or_default(self.num_gpu, -1),
                "num_thread": int_or_default(self.num_thread, 0),
                "num_predict": int_or_default(self.num_predict, 512),
                "repeat_last_n": int_or_default(self.repeat_last_n, 64),
                "repeat_penalty": float_or_default(self.repeat_penalty, 1.1),
                "tfs_z": float_or_default(self.tfs_z, 1.0),
                "top_k": int_or_default(self.top_k, 40),
                "top_p": float_or_default(self.top_p, 0.9),
                "temperature": float_or_default(self.temperature, 0.1),
                "keep_alive": str(self.keep_alive).strip() if self.keep_alive else "30m",
            }
            if self.format and str(self.format).strip():
                kwargs["format"] = str(self.format).strip()
            if self.mirostat in mirostat_map and mirostat_map[self.mirostat] > 0:
                kwargs["mirostat"] = mirostat_map[self.mirostat]
                if self.mirostat_eta is not None:
                    kwargs["mirostat_eta"] = float(self.mirostat_eta)
                if self.mirostat_tau is not None:
                    kwargs["mirostat_tau"] = float(self.mirostat_tau)
            if self.stop_tokens and str(self.stop_tokens).strip():
                kwargs["stop"] = [t.strip() for t in str(self.stop_tokens).split(",") if t.strip()]
            if self.metadata and isinstance(self.metadata, dict):
                kwargs["metadata"] = self.metadata

            return ChatOllama(**kwargs)
        except Exception as exc:
            raise ValueError(f"Unable to initialize Ollama: {exc}") from exc
