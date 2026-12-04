"""Schema of a registry entry itself – the YAML files are validated against this on load."""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SEMVER = r"^\d+\.\d+\.\d+$"


class ChangeLog(BaseModel):
    version: str = Field(pattern=SEMVER)
    date: str
    author: str
    change: str = Field(min_length=5)


class FewShot(BaseModel):
    title: str
    input: dict[str, Any]
    output: dict[str, Any]


class PromptEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9_]+$")
    version: str = Field(pattern=SEMVER)
    status: Literal["draft", "candidate", "production", "deprecated"] = "candidate"
    owner: str
    description: str = Field(min_length=20)
    task_type: Literal["extraction", "classification", "validation", "generation", "routing"]
    tags: list[str] = []
    input_schema: str
    output_schema: str
    system: str = Field(min_length=50)
    template: str = Field(min_length=20)
    few_shots: list[FewShot] = []
    template_vars: dict[str, str] = Field(default_factory=dict, description="var -> business_rules.yaml key")
    default_params: dict[str, Any]
    model_variants: dict[str, dict[str, Any]] = {}
    changelog: list[ChangeLog] = Field(min_length=1)
    created_at: str

    @field_validator("input_schema", "output_schema")
    @classmethod
    def dotted(cls, v):
        if not re.match(r"^schemas\.\w+\.\w+$", v):
            raise ValueError("schema must be a dotted path like schemas.classification.Classification")
        return v
