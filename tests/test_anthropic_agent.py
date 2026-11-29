from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from skillbench.agents.anthropic_agent import (
    AnthropicAgent,
    build_user_prompt,
    extract_python_block,
)
from skillbench.agents.base import AgentRequest


@dataclass
class Block:
    type: str
    text: str = ""


@dataclass
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass
class Response:
    content: list[Block]
    usage: Usage
    stop_reason: str = "end_turn"


@dataclass
class FakeMessages:
    response: Response
    calls: list[dict[str, Any]] = field(default_factory=list)

    def create(self, **kwargs: Any) -> Response:
        self.calls.append(kwargs)
        return self.response


@dataclass
class FakeClient:
    messages: FakeMessages


def make_agent(response: Response) -> tuple[AnthropicAgent, FakeMessages]:
    messages = FakeMessages(response)
    return AnthropicAgent(FakeClient(messages), model="claude-haiku-5-5"), messages  # type: ignore[arg-type]


@pytest.fixture
def request_in(tmp_path: Path) -> AgentRequest:
    (tmp_path / "starter.py").write_text("def answer():\n    pass\n")
    return AgentRequest(
        system="SKILL", prompt="Return 42.", workspace=tmp_path, target_file="starter.py"
    )


def test_run_writes_code_and_counts_tokens(request_in: AgentRequest) -> None:
    reply = "Here:\n```python\ndef answer():\n    return 42\n```"
    content = [Block("thinking"), Block("text", reply)]
    agent, messages = make_agent(Response(content, Usage(100, 20)))
    result = agent.run(request_in)
    assert result.wrote_file
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (100, 20, 120)
    assert (request_in.workspace / "starter.py").read_text() == "def answer():\n    return 42\n"
    call = messages.calls[0]
    assert call["system"] == "SKILL"
    assert set(call) == {"model", "max_tokens", "system", "messages"}
    assert "def answer():\n    pass" in call["messages"][0]["content"]


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_unusable_stop_reason_writes_no_file(request_in: AgentRequest, stop_reason: str) -> None:
    content = [Block("text", "```python\ndef answer():\n    return 1\n```")]
    agent, _ = make_agent(Response(content, Usage(10, 5), stop_reason=stop_reason))
    result = agent.run(request_in)
    assert not result.wrote_file
    assert "pass" in (request_in.workspace / "starter.py").read_text()


def test_reply_without_code_writes_no_file(request_in: AgentRequest) -> None:
    agent, _ = make_agent(Response([Block("text", "I cannot help with that.")], Usage(10, 5)))
    assert not agent.run(request_in).wrote_file


def test_extract_prefers_python_fence() -> None:
    text = "```\nnot this\n```\n```python\ndef f():\n    return 1\n```"
    assert extract_python_block(text) == "def f():\n    return 1\n"


def test_extract_falls_back_to_bare_fence() -> None:
    assert extract_python_block("Sure.\n```\ndef f(): pass\n```") == "def f(): pass\n"


def test_extract_accepts_bare_code() -> None:
    code = "import re\n\ndef f():\n    return 1\n"
    assert extract_python_block(code) == code


def test_extract_rejects_prose_before_code() -> None:
    assert extract_python_block("Here is the code:\ndef f():\n    return 1\n") is None


def test_extract_rejects_text_without_def() -> None:
    assert extract_python_block("import os") is None


def test_user_prompt_names_file_and_format() -> None:
    text = build_user_prompt("Do it.", "starter.py", "x = 1")
    assert text.startswith("Do it.")
    assert "`starter.py`" in text
    assert "```python\nx = 1\n```" in text
    assert "single ```python fenced block and nothing else" in text
