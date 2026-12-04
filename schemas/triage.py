"""Prompt 2 – issue_classifier: normalised issue -> priority, assignment, SLA."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import (ASSIGNEE_BY_PRIORITY, CLINICAL_DEFECT_TYPES, CLINICAL_MODULES, SLA_HOURS, AssignedTeam,
                     IssueType, Module, Priority, ResolverTeam)
from .normalise import NormalisedIssue


class ClassifierInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue: NormalisedIssue
    environment: Literal["uat_qa", "production"] = "uat_qa"


class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=r"^RPM-\d{3}[a-z]?$")
    module: Module = Field(description="copied from the input")
    issue_type: IssueType = Field(description="copied from the input")
    priority: Priority
    assigned_team: AssignedTeam
    resolver_team: ResolverTeam
    resolution_sla_hours: int = Field(gt=0, le=240)
    clinical_safety_flag: bool
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=20, max_length=400)

    @model_validator(mode="after")
    def rules(self):
        p = self.priority.value
        # BR-T1: Product Manager triage – P1 Senior Dev, P2 Junior Dev, P3 UI/UX | Backend | Junior Dev, P4 Team Leader.
        if self.assigned_team not in ASSIGNEE_BY_PRIORITY[p]:
            raise ValueError(f"BR-T1: {p} must be assigned to {sorted(ASSIGNEE_BY_PRIORITY[p])}")
        # BR-T2: SLA hours follow priority.
        if self.resolution_sla_hours != SLA_HOURS[p]:
            raise ValueError(f"BR-T2: {p} resolution SLA is {SLA_HOURS[p]} h")
        # BR-T3: clinical override – a bug that can hide or falsify an alert/vital/escalation/notification is >= P2.
        clinical = self.module in CLINICAL_MODULES and self.issue_type in CLINICAL_DEFECT_TYPES
        if self.clinical_safety_flag != clinical:
            raise ValueError("BR-T3: clinical_safety_flag must be true exactly for alert/vital/escalation/notification "
                             "functional or data-integrity defects")
        if clinical and p in ("P3", "P4"):
            raise ValueError("BR-T3: clinical-safety defects must be P1 or P2")
        return self
