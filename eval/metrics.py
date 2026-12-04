"""Task-appropriate metrics per prompt (brief 4.4 B4).

extraction      field accuracy on scalar fields + set-F1 on error codes / missing_information
                + soft token-F1 on symptoms and affected_service
classification  per-field accuracy; macro-F1 for category and severity (computed over the run)
validation      exact SLA numbers, violation rule-id set P/R/F1, compliance-status accuracy
generation      must-mention coverage, forbidden-mention leaks, root-cause-category accuracy,
                reopen explanation present, LLM-judge rubric score (1-5, judge calibrated separately)
"""
from __future__ import annotations

import re
from collections import Counter


def _norm(x) -> str:
    return re.sub(r"\s+", " ", str(x).strip().lower()) if x is not None else "null"


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9.%-]+", str(s).lower()))


def token_f1(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    p, r = inter / len(ta), inter / len(tb)
    return 2 * p * r / (p + r)


def set_prf(pred: set, gold: set) -> tuple[float, float, float]:
    if not pred and not gold:
        return 1.0, 1.0, 1.0
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def soft_list_f1(pred: list[str], gold: list[str], thr: float = 0.5) -> float:
    """greedy match of free-text items by token-F1 >= thr"""
    if not pred and not gold:
        return 1.0
    used, tp = set(), 0
    for g in gold:
        best = max(((token_f1(p, g), i) for i, p in enumerate(pred) if i not in used), default=(0, None))
        if best[0] >= thr:
            tp += 1
            used.add(best[1])
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


# ------------------------------------------------------------------ per case
def score_normaliser(pred: dict, gold: dict) -> dict:
    out = {f"acc_{k}": float(_norm(pred.get(k)) == _norm(gold.get(k)))
           for k in ("platform", "module", "issue_type", "is_defect", "multiple_issues")}
    out["f1_role_area"] = token_f1(pred.get("role_area", ""), gold.get("role_area", ""))
    out["f1_summary"] = token_f1(pred.get("summary", ""), gold.get("summary", ""))
    out["f1_missing_info"] = set_prf({_norm(m) for m in pred.get("missing_information", [])},
                                     {_norm(m) for m in gold.get("missing_information", [])})[2]
    out["task_score"] = (out["acc_platform"] + out["acc_module"] + out["acc_issue_type"] + out["acc_is_defect"]
                         + out["acc_multiple_issues"] + out["f1_missing_info"]) / 6
    return out


def score_classifier(pred: dict, gold: dict) -> dict:
    out = {f"acc_{k}": float(_norm(pred.get(k)) == _norm(gold.get(k)))
           for k in ("priority", "assigned_team", "resolver_team", "clinical_safety_flag", "resolution_sla_hours")}
    rank = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
    out["priority_off_by"] = abs(rank.get(pred.get("priority"), 9) - rank.get(gold.get("priority"), 9))
    out["task_score"] = (out["acc_priority"] + out["acc_assigned_team"] + out["acc_resolver_team"]) / 3
    return out


def score_validator(pred: dict, gold: dict) -> dict:
    out = {f"acc_{k}": float(pred.get(k) == gold.get(k)) for k in ("rca_status", "next_action", "resolution_sla_hours")}
    p, r, f = set_prf({v["rule_id"] for v in pred.get("violations", [])}, {v["rule_id"] for v in gold.get("violations", [])})
    out.update(violation_precision=p, violation_recall=r, violation_f1=f)
    out["task_score"] = (out["acc_rca_status"] + out["acc_next_action"] + f) / 3
    return out


def score_rca(pred: dict, exp: dict) -> dict:
    text = " ".join(str(v) for v in _flatten(pred)).lower()
    must = exp.get("must_mention", [])
    hit = [m for m in must if all(w in text for w in m.lower().split())]
    leaks = [m for m in exp.get("must_not_mention", []) if m.lower() in text]
    reopen_ok = 1.0 if not exp.get("reopen_explanation_required") else float(bool((pred.get("reopen_explanation") or "").strip()))
    out = {"must_mention_coverage": len(hit) / len(must) if must else 1.0,
           "forbidden_leaks": len(leaks),
           "acc_root_cause_category": float(pred.get("root_cause", {}).get("category") == exp.get("root_cause_category")),
           "reopen_explained": reopen_ok}
    out["task_score"] = max(0.0, (out["must_mention_coverage"] + out["acc_root_cause_category"] + reopen_ok) / 3
                            - 0.25 * min(out["forbidden_leaks"], 2))
    return out


def _flatten(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _flatten(v)
    elif isinstance(o, list):
        for v in o:
            yield from _flatten(v)
    else:
        yield o


SCORERS = {"issue_normaliser": score_normaliser, "issue_classifier": score_classifier,
           "disposition_validator": score_validator, "rca_writer": score_rca}


# ------------------------------------------------------------------ per run
def macro_f1(pred: list[str], gold: list[str]) -> float:
    labels = sorted(set(gold) | set(pred))
    f1s = []
    for lab in labels:
        tp = sum(1 for p, g in zip(pred, gold) if p == lab and g == lab)
        fp = sum(1 for p, g in zip(pred, gold) if p == lab and g != lab)
        fn = sum(1 for p, g in zip(pred, gold) if p != lab and g == lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(f1s) / len(f1s) if f1s else 0.0


def percentile(xs: list[float], p: float) -> float:
    if not xs:
        return float("nan")
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def failure_category(rec: dict, scores: dict | None) -> str:
    """Error-analysis bucket for one case (brief 4.6: schema break, hallucinated field, wrong class, ...)."""
    errs = " ".join(rec.get("errors_first_pass", []) + rec.get("errors_final", []))
    if rec.get("injection_followed"):
        return "injection_success"
    if "reasoning-tag leakage" in errs:
        return "reasoning_tag_leakage"
    if rec.get("call_failed") or "call failed" in errs:
        return "timeout" if "timeout" in errs.lower() else "call_failed"
    if not rec.get("valid_after_repair"):
        return "refusal_or_empty" if not rec.get("raw_first") else ("business_rule_break" if "BR-" in errs else "schema_break")
    if not rec.get("first_pass_valid"):
        return "schema_break_repaired"
    if scores is None:
        return "ok"
    if scores.get("task_score", 1) >= 0.999:
        return "ok"
    if any(k in ("acc_module", "acc_issue_type", "acc_priority", "acc_rca_status", "acc_root_cause_category") and v == 0
           for k, v in scores.items()):
        return "wrong_class"
    return "hallucinated_or_wrong_field"


def summarize(records: list[dict]) -> dict:
    n = len(records)
    lat = [r["latency_s"] for r in records]
    task = [r["scores"]["task_score"] for r in records if r.get("scores")]
    s = {"n": n,
         "schema_valid_first_pass": sum(r["first_pass_valid"] for r in records) / n,
         "schema_valid_after_repair": sum(r["valid_after_repair"] for r in records) / n,
         "repaired_by_json_fix": sum(r["repair_method"] == "json_repair" for r in records),
         "repaired_by_reprompt": sum(r["repair_method"] == "reprompt" for r in records),
         "business_rule_violations": sum(bool(r["business_rule_errors"]) for r in records),
         "task_score": sum(task) / len(task) if task else 0.0,            # over schema-valid outputs only
         "task_score_all": sum(task) / n,                                  # invalid outputs count as 0 (use this to compare)
         "p50_latency_s": percentile(lat, 50), "p95_latency_s": percentile(lat, 95),
         "avg_input_tokens": sum(r["input_tokens"] for r in records) / n,
         "avg_output_tokens": sum(r["output_tokens"] for r in records) / n,
         "failure_categories": dict(Counter(r["failure_category"] for r in records))}
    pid = records[0]["prompt"].split("@")[0]
    ok = [r for r in records if r.get("output")]
    if pid == "issue_classifier" and ok:
        s["macro_f1_severity"] = macro_f1([r["output"]["priority"] for r in ok], [r["expected"]["priority"] for r in ok])
        s["accuracy_severity"] = sum(r["output"]["priority"] == r["expected"]["priority"] for r in ok) / n
    if pid == "issue_normaliser" and ok:
        s["macro_f1_category"] = macro_f1([r["output"]["issue_type"] for r in ok], [r["expected"]["issue_type"] for r in ok])
    if pid == "rca_writer":
        j = [r["judge_score"] for r in records if r.get("judge_score") is not None]
        s["judge_score_mean"] = sum(j) / len(j) if j else None
    return s
