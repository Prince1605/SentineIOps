"""Tool contract: unique name, description, typed input/output, validation, handler, errors."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from ..config import Settings


class ToolError(Exception):
    def __init__(self, type: str, message: str, retryable: bool = False, hint: str | None = None):
        super().__init__(message)
        self.type, self.message, self.retryable, self.hint = type, message, retryable, hint


@dataclass
class ToolContext:
    settings: Settings


class Tool:
    name: str = ""
    description: str = ""
    input_model: type[BaseModel]
    output_model: type[BaseModel]

    def run(self, args: Any, ctx: ToolContext) -> Any:  # pragma: no cover - interface
        raise NotImplementedError

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_model.model_json_schema(),
            "output_schema": self.output_model.model_json_schema(),
        }
