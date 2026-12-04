"""Prompt 3 – disposition_validator: TL decision + history -> RCA decision, next action, rule checks."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import (ASSIGNEE_BY_PRIORITY, NEXT_ACTION, NO_RCA_DISPOSITIONS, SLA_HOURS, AssignedTeam, Disposition,
                     IssueType, Module, Priority)

NextAction = Literal["write_rca", "fix_note_only", "close_with_explanation", "answer_reporter", "move_to_backlog",
                     "link_to_original", "ask_reporter", "keep_open"]
RuleId = Literal["ASSIGNEE_MISMATCH", "DUPLICATE_WITHOUT_LINK", "NON_DEFECT_WITHOUT_EXPLANATION",
                 "CLOSED_WITHOUT_RETEST"]   # only rules defined in business_rules.yaml (REOPEN_NOT_LINKED removed 03-12)


class ValidatorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=r"^RPM-\d{3}[a-z]?$")
    summary: str = Field(min_length=5, max_length=300)
    module: Module
    issue_type: IssueType
    priority: Priority
    assigned_team: AssignedTeam
    disposition: Disposition
    status_history: list[str] = Field(min_length=1, max_length=12, description="status entries in order")
    reopened: bool
    duplicate_of: str | None = None
    tl_note: str | None = Field(default=None, max_length=400)
    resolution_note: str | None = Field(default=None, max_length=600)


class Violation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: RuleId
    evidence: str = Field(min_length=10, max_length=250)


class DispositionReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=r"^RPM-\d{3}[a-z]?$")
    priority: Priority = Field(description="copied from the input")
    disposition: Disposition = Field(description="copied from the input")
    reopened: bool = Field(description="copied from the input")
    rca_status: Literal["required", "not_required", "pending"]
    next_action: NextAction
    resolution_sla_hours: int = Field(gt=0, le=240)
    violations: list[Violation] = Field(default_factory=list, max_length=5)
    reporter_message: str = Field(min_length=15, max_length=400, description="one short note to the reporter")

    @model_validator(mode="after")
    def rules(self):
        p, d = self.priority.value, self.disposition
        # BR-D1: RCA rule – fixed and (P1/P2 or reopened) -> required; open -> pending; non-defect -> not required.
        if d == "open":
            expected = "pending"
        elif d in NO_RCA_DISPOSITIONS:
            expected = "not_required"
        else:
            expected = "required" if (p in ("P1", "P2") or self.reopened) else "not_required"
        if self.rca_status != expected:
            raise ValueError(f"BR-D1: disposition {d}, {p}, reopened={self.reopened} -> rca_status must be {expected}")
        # BR-D2: next action follows the disposition.
        want = NEXT_ACTION.get(d) or ("write_rca" if expected == "required" else "fix_note_only")
        if self.next_action != want:
            raise ValueError(f"BR-D2: disposition {d} -> next_action must be {want}")
        # BR-D3: SLA hours follow priority.
        if self.resolution_sla_hours != SLA_HOURS[p]:
            raise ValueError(f"BR-D3: {p} resolution SLA is {SLA_HOURS[p]} h")
        return self


def expected_violations(inp: ValidatorInput) -> list[str]:
    """Reference implementation of the rule checks (used to build and score the golden set)."""
    v = []
    if inp.assigned_team not in ASSIGNEE_BY_PRIORITY[inp.priority.value]:
        v.append("ASSIGNEE_MISMATCH")
    if inp.disposition == "duplicate" and not inp.duplicate_of:
        v.append("DUPLICATE_WITHOUT_LINK")
    if inp.disposition in ("not_a_bug", "by_design") and not (inp.tl_note or inp.resolution_note):
        v.append("NON_DEFECT_WITHOUT_EXPLANATION")
    if inp.disposition == "fixed" and not any("check" in s.lower() or "pass" in s.lower() or "tested" in s.lower()
                                              for s in inp.status_history):
        v.append("CLOSED_WITHOUT_RETEST")
    return v
