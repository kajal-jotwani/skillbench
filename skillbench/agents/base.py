"""Agent protocol: given a skill (system prompt) and a task, write the solution file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class AgentRequest:
    system: str
    prompt: str
    workspace: Path
    target_file: str


@dataclass(frozen=True)
class AgentResult:
    input_tokens: int
    output_tokens: int
    response_text: str
    wrote_file: bool

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class Agent(Protocol):
    def run(self, request: AgentRequest) -> AgentResult: ...
