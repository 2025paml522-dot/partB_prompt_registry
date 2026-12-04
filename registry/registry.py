"""File-based, versioned Prompt Registry.

Layout:  registry/prompts/<prompt_id>/<semver>.yaml   +   registry/business_rules.yaml

    from registry.registry import PromptRegistry
    reg = PromptRegistry()
    reg.list()                                             # ids, versions, status
    p = reg.get("issue_classifier", version="1.1.0", model="qwen3:8b")
    msgs = p.render({"issue": {...}})                     # validates input with the Pydantic input schema
    p.params                                               # default_params merged with the model variant
    out = p.parse(text)                                    # validates model output with the output schema

version may be an exact semver, "latest" (highest semver) or "production" (highest with status production).
Model variants resolve by exact model name, then by family prefix (e.g. "qwen3:14b" -> "qwen3:8b" entry).
"""
from __future__ import annotations

import importlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from schemas.registry_entry import PromptEntry  # noqa: E402
_env = Environment(undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
_env.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)


def _semver_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def load_schema(dotted: str) -> type[BaseModel]:
    mod, cls = dotted.rsplit(".", 1)
    return getattr(importlib.import_module(mod), cls)


@dataclass
class ResolvedPrompt:
    entry: PromptEntry
    model: str | None
    params: dict[str, Any]
    rules: dict[str, str]
    input_model: type[BaseModel] = field(init=False)
    output_model: type[BaseModel] = field(init=False)

    def __post_init__(self):
        self.input_model = load_schema(self.entry.input_schema)
        self.output_model = load_schema(self.entry.output_schema)

    @property
    def key(self) -> str:
        return f"{self.entry.id}@{self.entry.version}"

    def output_json_schema(self) -> dict:
        return self.output_model.model_json_schema()

    def render(self, data: dict | BaseModel) -> list[dict]:
        inp = data if isinstance(data, BaseModel) else self.input_model.model_validate(data)
        ctx = {var: self.rules[key] for var, key in self.entry.template_vars.items()}
        system = _env.from_string(self.entry.system).render(**ctx)
        user = _env.from_string(self.entry.template).render(
            **ctx,
            input=inp.model_dump(mode="json"),
            input_json=inp.model_dump_json(),
            few_shots=[fs.model_dump() for fs in self.entry.few_shots],
            output_json_schema=json.dumps(self.output_json_schema(), separators=(",", ":")),
        )
        return [{"role": "system", "content": system.strip()}, {"role": "user", "content": user.strip()}]

    def parse(self, text: str) -> BaseModel:
        return self.output_model.model_validate_json(text)


class PromptRegistry:
    def __init__(self, root: Path | str = ROOT):
        self.root = Path(root)
        self.rules: dict[str, str] = yaml.safe_load((self.root / "business_rules.yaml").read_text(encoding="utf-8"))
        self.entries: dict[str, dict[str, PromptEntry]] = {}
        for f in sorted((self.root / "prompts").glob("*/*.yaml")):
            raw = yaml.safe_load(f.read_text(encoding="utf-8"))
            e = PromptEntry.model_validate(raw)
            if f.stem != e.version or f.parent.name != e.id:
                raise ValueError(f"{f}: file name must be <id>/<version>.yaml")
            missing = [k for k in e.template_vars.values() if k not in self.rules]
            if missing:
                raise ValueError(f"{f}: business rule keys not found: {missing}")
            load_schema(e.input_schema), load_schema(e.output_schema)  # fail fast on bad schema paths
            self.entries.setdefault(e.id, {})[e.version] = e

    # ------------------------------------------------------------------ API
    def list(self) -> list[dict]:
        return [{"id": pid, "versions": sorted(vs, key=_semver_key), "production": self._resolve_version(pid, "production"),
                 "owner": vs[max(vs, key=_semver_key)].owner, "task_type": vs[max(vs, key=_semver_key)].task_type}
                for pid, vs in sorted(self.entries.items())]

    def ids(self) -> list[str]:
        return sorted(self.entries)

    def _resolve_version(self, pid: str, version: str) -> str:
        vs = self.entries[pid]
        if version == "latest":
            return max(vs, key=_semver_key)
        if version == "production":
            prod = [v for v, e in vs.items() if e.status == "production"]
            return max(prod or vs, key=_semver_key)
        if version not in vs:
            raise KeyError(f"{pid} has no version {version}; available {sorted(vs)}")
        return version

    def get(self, pid: str, version: str = "production", model: str | None = None) -> ResolvedPrompt:
        if pid not in self.entries:
            raise KeyError(f"unknown prompt {pid}; available {self.ids()}")
        e = self.entries[pid][self._resolve_version(pid, version)]
        params = dict(e.default_params)
        if model:
            variant = e.model_variants.get(model)
            if variant is None:
                fam = model.split(":")[0].split("-")[0]
                variant = next((v for k, v in e.model_variants.items() if k.split(":")[0].split("-")[0] == fam), {})
            params.update(variant)
        return ResolvedPrompt(e, model, params, self.rules)

    def diff(self, pid: str, v1: str, v2: str) -> str:
        import difflib
        a, b = self.entries[pid][v1], self.entries[pid][v2]
        ta = yaml.safe_dump(a.model_dump(exclude={"changelog"}), sort_keys=False, allow_unicode=True).splitlines()
        tb = yaml.safe_dump(b.model_dump(exclude={"changelog"}), sort_keys=False, allow_unicode=True).splitlines()
        return "\n".join(difflib.unified_diff(ta, tb, f"{pid}@{v1}", f"{pid}@{v2}", lineterm=""))


if __name__ == "__main__":
    reg = PromptRegistry()
    for row in reg.list():
        print(row)
