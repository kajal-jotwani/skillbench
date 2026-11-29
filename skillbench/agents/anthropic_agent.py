"""Claude via the anthropic SDK: one message in, one complete solution file out."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import anthropic

from skillbench.agents.base import AgentRequest, AgentResult

DEFAULT_MAX_TOKENS = 8192
UNUSABLE_STOP_REASONS = frozenset({"refusal", "max_tokens"})
PYTHON_FENCE = re.compile(r"```python[^\n]*\n(.*?)```", re.DOTALL)
BARE_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
CODE_LINE_STARTS = ("def ", "class ", "import ", "from ", "@", "#", '"""', "'''")

logger = logging.getLogger(__name__)


def build_user_prompt(prompt: str, target_file: str, starter_source: str) -> str:
    return (
        f"{prompt}\n\n"
        f"Write the solution in the file `{target_file}`. Its current contents:\n\n"
        f"```python\n{starter_source}\n```\n\n"
        f"Reply with the complete final contents of `{target_file}` in a single "
        "```python fenced block and nothing else."
    )


def _looks_like_python(text: str) -> bool:
    if "def " not in text:
        return False
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    return first_line.lstrip().startswith(CODE_LINE_STARTS)


def extract_python_block(text: str) -> str | None:
    """The code the model sent: python fence, then any fence, then bare code."""
    for fence in (PYTHON_FENCE, BARE_FENCE):
        match = fence.search(text)
        if match:
            return match.group(1)
    return text if _looks_like_python(text) else None


def response_text(response: Any) -> str:
    return "".join(block.text for block in response.content if block.type == "text")


def _read_starter(path: Path) -> str:
    return path.read_text() if path.exists() else ""


class AnthropicAgent:
    def __init__(
        self, client: anthropic.Anthropic, model: str, max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> None:
        self._client = client
        self._model = model
        self._max_tokens = max_tokens

    def run(self, request: AgentRequest) -> AgentResult:
        target = request.workspace / request.target_file
        user_text = build_user_prompt(request.prompt, request.target_file, _read_starter(target))
        # no temperature, top_p or thinking: current models reject them or default to adaptive
        response = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=request.system,
            messages=[{"role": "user", "content": user_text}],
        )
        text = response_text(response)
        code = None
        if response.stop_reason in UNUSABLE_STOP_REASONS:
            logger.info("stop_reason %s; no file written", response.stop_reason)
        else:
            code = extract_python_block(text)
        if code is not None:
            target.write_text(code if code.endswith("\n") else code + "\n")
        return AgentResult(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            response_text=text,
            wrote_file=code is not None,
        )
