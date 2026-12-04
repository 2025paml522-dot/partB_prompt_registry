"""Ollama client + output parsing with first-pass / repair accounting.

Decoding modes (reported separately, brief constraint 9):
  json    first pass with Ollama JSON mode (format="json")          <- default
  free    first pass with no format constraint (pure prompt following)
  schema  constrained decoding with the Pydantic JSON schema (format=<schema>) – a repair STRATEGY,
          run it as its own experiment, never mixed into first-pass numbers
Repair ladder after a failed first pass:
  1. local JSON repair (strip <think>, code fences, prose; fix trailing commas / Python literals)
  2. one re-prompt that shows the validation errors
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import requests
import yaml
from pydantic import ValidationError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THINK = re.compile(r"<think>.*?</think>", re.S)


@dataclass
class CallResult:
    text: str
    thinking: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    raw: dict = field(default_factory=dict)


def load_models_config() -> dict:
    with open(os.path.join(ROOT, "models", "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


class OllamaChat:
    def __init__(self, host: str | None = None, timeout: int = 600):
        cfg = load_models_config()["provider"]
        self.host = (host or cfg["host"]).rstrip("/")
        self.timeout = cfg.get("timeout_s", timeout)

    def model_info(self, model: str) -> dict:
        try:
            d = requests.post(f"{self.host}/api/show", json={"model": model}, timeout=30).json()
            det = d.get("details", {})
            return {"parameter_size": det.get("parameter_size"), "quantization": det.get("quantization_level"),
                    "family": det.get("family"), "format": det.get("format")}
        except Exception as e:
            return {"error": str(e)}

    def chat(self, model: str, messages: list[dict], params: dict, fmt=None) -> CallResult:
        opts = {"temperature": params.get("temperature", 0.0), "seed": params.get("seed", 42),
                "num_predict": params.get("max_tokens", 1024), "top_p": params.get("top_p", 1.0),
                "num_ctx": params.get("num_ctx", 8192)}
        payload = {"model": model, "messages": messages, "stream": False, "options": opts}
        if "think" in params:
            payload["think"] = params["think"]
        if fmt is not None:
            payload["format"] = fmt
        t0 = time.perf_counter()
        r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        if r.status_code == 400 and "think" in payload:      # model without thinking support
            payload.pop("think")
            r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        d = r.json()
        msg = d.get("message", {})
        text = msg.get("content", "")
        thinking = msg.get("thinking", "") or "".join(THINK.findall(text))
        if params.get("strip_think_tags", True):
            text = THINK.sub("", text)
            text = re.sub(r"^.*?</think>", "", text, flags=re.S)   # unclosed opening tag
        return CallResult(text.strip(), thinking, d.get("prompt_eval_count", 0), d.get("eval_count", 0),
                          time.perf_counter() - t0, {"done_reason": d.get("done_reason")})


class OpenAICompatChat:
    """Hosted open-weight endpoint with an OpenAI-compatible API (brief constraint 15).

    provider = groq | openrouter ; API key in env var GROQ_API_KEY / OPENROUTER_API_KEY.
    Model ids: Groq "openai/gpt-oss-20b"; OpenRouter "openai/gpt-oss-20b" (or ":free" variant).
    """
    BASES = {"groq": "https://api.groq.com/openai/v1", "openrouter": "https://openrouter.ai/api/v1"}

    def __init__(self, provider: str, timeout: int = 300):
        if provider not in self.BASES:
            raise ValueError(f"unknown provider {provider}; use one of {list(self.BASES)}")
        key = os.environ.get(f"{provider.upper()}_API_KEY")
        if not key:
            raise SystemExit(f"set the environment variable {provider.upper()}_API_KEY first")
        self.provider, self.base, self.key, self.timeout = provider, self.BASES[provider], key, timeout

    def model_info(self, model):
        return {"parameter_size": "hosted", "quantization": f"{self.provider} hosted (provider default)",
                "family": model}

    def chat(self, model, messages, params, fmt=None):
        body = {"model": model, "messages": messages, "temperature": params.get("temperature", 0.0),
                "max_tokens": params.get("max_tokens", 1024), "seed": params.get("seed", 42),
                "top_p": params.get("top_p", 1.0)}
        if fmt is not None:
            body["response_format"] = {"type": "json_object"}
        if isinstance(params.get("think"), str):          # gpt-oss reasoning effort: low | medium | high
            body["reasoning_effort"] = params["think"]
        waited = 0.0
        for attempt in range(6):                            # free tiers rate-limit: wait and retry
            t0 = time.perf_counter()                        # latency = the request that answered, not the waits
            r = requests.post(f"{self.base}/chat/completions", json=body, timeout=self.timeout,
                              headers={"Authorization": f"Bearer {self.key}"})
            if r.status_code != 429:
                break
            wait = float(r.headers.get("retry-after", 20 * (attempt + 1)))
            print(f"    rate limited, waiting {wait:.0f}s (not counted in latency)")
            time.sleep(wait)
            waited += wait
        if r.status_code == 400 and "reasoning_effort" in body:   # provider without that option
            body.pop("reasoning_effort")
            t0 = time.perf_counter()
            r = requests.post(f"{self.base}/chat/completions", json=body, timeout=self.timeout,
                              headers={"Authorization": f"Bearer {self.key}"})
        if r.status_code != 200:
            raise RuntimeError(f"{self.provider} {r.status_code}: {r.text[:300]}")
        d = r.json()
        msg = d["choices"][0]["message"]
        u = d.get("usage", {})
        text = THINK.sub("", msg.get("content") or "").strip()
        thinking = msg.get("reasoning") or msg.get("reasoning_content") or ""
        return CallResult(text, thinking, u.get("prompt_tokens", 0), u.get("completion_tokens", 0),
                          time.perf_counter() - t0, {"provider": self.provider, "rate_limit_wait_s": waited})


class MockChat:
    """Offline stand-in for tests: returns `oracle` JSON, optionally broken once to exercise repair."""

    def __init__(self, oracle: dict | None = None, break_first: bool = False):
        self.oracle, self.break_first, self.calls = oracle or {}, break_first, 0

    def model_info(self, model):
        return {"parameter_size": "mock", "quantization": "none"}

    def chat(self, model, messages, params, fmt=None):
        self.calls += 1
        txt = json.dumps(self.oracle)
        if self.break_first and self.calls == 1:
            txt = "<think>reasoning</think>Sure! ```json\n" + txt[:-1] + ",}\n```"
        n_in = sum(len(m["content"]) for m in messages) // 4
        return CallResult(txt, "", n_in, len(txt) // 4, 0.01)


# ---------------------------------------------------------------------- parsing / repair
def repair_json(text: str) -> str:
    t = THINK.sub("", text)
    t = re.sub(r"```(?:json)?", "", t)
    s, e = t.find("{"), t.rfind("}")
    if s == -1 or e == -1:
        return t
    t = t[s:e + 1]
    t = re.sub(r",\s*([}\]])", r"\1", t)
    t = t.replace("“", '"').replace("”", '"').replace("’", "'")
    t = re.sub(r"\bNone\b", "null", t)
    t = re.sub(r"\bTrue\b", "true", t)
    t = re.sub(r"\bFalse\b", "false", t)
    return t


def _errors(exc: Exception) -> list[str]:
    if isinstance(exc, ValidationError):
        return [f"{'.'.join(map(str, e['loc'])) or '<root>'}: {e['msg']}" for e in exc.errors()][:12]
    return [str(exc)[:300]]


def run_prompt(client, prompt, data, decoding: str = "json", allow_reprompt: bool = True) -> dict:
    """Render -> call -> validate, with the repair ladder. Returns a result record (never raises)."""
    rec = {"prompt": prompt.key, "model": prompt.model, "decoding": decoding, "first_pass_valid": False,
           "valid_after_repair": False, "repair_method": "", "errors_first_pass": [], "errors_final": [],
           "business_rule_errors": [], "input_tokens": 0, "output_tokens": 0, "latency_s": 0.0,
           "llm_calls": 0, "output": None, "raw_first": "", "thinking_chars": 0}
    msgs = prompt.render(data)
    fmt = {"json": "json", "free": None, "schema": prompt.output_json_schema()}[decoding]
    t0 = time.perf_counter()
    try:
        r = client.chat(prompt.model, msgs, prompt.params, fmt)
    except Exception as e:  # keep the wall-clock time so timeouts are visible in latency stats
        rec["errors_final"] = [f"call failed: {type(e).__name__}: {e}"]
        rec["latency_s"] = time.perf_counter() - t0
        rec["call_failed"] = True
        return rec
    rec.update(input_tokens=r.input_tokens, output_tokens=r.output_tokens, latency_s=r.latency_s, llm_calls=1,
               raw_first=r.text[:4000], thinking_chars=len(r.thinking))
    if "<think>" in r.text or "</think>" in r.text:
        rec["errors_first_pass"].append("reasoning-tag leakage")

    try:  # first pass: the raw text must already be a valid object
        obj = prompt.parse(r.text)
        rec.update(first_pass_valid=True, valid_after_repair=True, output=obj.model_dump(mode="json"))
        return rec
    except Exception as e:
        rec["errors_first_pass"] += _errors(e)
        rec["business_rule_errors"] = [x for x in rec["errors_first_pass"] if "BR-" in x]

    try:  # repair 1: local JSON repair
        obj = prompt.parse(repair_json(r.text))
        rec.update(valid_after_repair=True, repair_method="json_repair", output=obj.model_dump(mode="json"))
        return rec
    except Exception as e:
        last = e

    if allow_reprompt:  # repair 2: re-prompt with the validation errors
        fix = msgs + [{"role": "assistant", "content": r.text[:6000]},
                      {"role": "user", "content": "Your JSON failed validation:\n- " + "\n- ".join(_errors(last)) +
                       "\nReturn ONLY the corrected JSON object that satisfies the schema and the business rules."}]
        try:
            r2 = client.chat(prompt.model, fix, prompt.params, fmt)
            rec["input_tokens"] += r2.input_tokens
            rec["output_tokens"] += r2.output_tokens
            rec["latency_s"] += r2.latency_s
            rec["llm_calls"] += 1
            obj = prompt.parse(repair_json(r2.text))
            rec.update(valid_after_repair=True, repair_method="reprompt", output=obj.model_dump(mode="json"))
            return rec
        except Exception as e:
            last = e
    rec["errors_final"] = _errors(last)
    rec["business_rule_errors"] = sorted({x for x in rec["errors_first_pass"] + rec["errors_final"] if "BR-" in x})
    return rec
