"""Prompt 4 – rca_writer: fixed P1/P2 (or reopened) defect + engineer notes -> client RCA."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import CLINICAL_MODULES, Module, Platform, Priority, ResolverTeam, RootCauseCategory


class EngineerNotes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    root_cause_category: RootCauseCategory
    root_cause: str = Field(min_length=20, max_length=800)
    fix_done: str = Field(min_length=10, max_length=600)
    preventive_action: str = Field(min_length=5, max_length=400)
    retest_result: str = Field(min_length=3, max_length=120)


class RCAInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=r"^RPM-\d{3}[a-z]?$")
    summary: str = Field(min_length=10, max_length=300)
    platform: Platform
    module: Module
    priority: Priority
    environment: Literal["uat_qa", "production"] = "uat_qa"
    reopened: bool
    resolver_team: ResolverTeam
    notes: EngineerNotes


class RootCause(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: RootCauseCategory
    statement: str = Field(min_length=20, max_length=400)
    five_whys: list[str] = Field(min_length=3, max_length=5)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=10, max_length=200)
    owner_team: ResolverTeam
    due_in_days: int = Field(ge=1, le=60)


class RCAReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=r"^RPM-\d{3}[a-z]?$")
    title: str = Field(min_length=10, max_length=120)
    priority: Priority = Field(description="copied from the input")
    module: Module = Field(description="copied from the input")
    impact: str = Field(min_length=20, max_length=500)
    root_cause: RootCause
    fix: str = Field(min_length=15, max_length=500)
    retest: str = Field(min_length=5, max_length=200)
    reopen_explanation: str | None = Field(default=None, max_length=400,
                                           description="why the first fix failed (required if reopened)")
    preventive_actions: list[Action] = Field(min_length=1, max_length=5)
    patient_safety_assessment: str = Field(min_length=15, max_length=400)
    privacy_assessment: str = Field(min_length=15, max_length=300)
    data_masking_confirmed: bool

    @model_validator(mode="after")
    def rules(self):
        # BR-R1: P1 RCA actions due within 5 working days (7 calendar days); P2 within 10 working days (14 days).
        limit = {"P1": 7, "P2": 14}.get(self.priority.value, 60)
        if any(a.due_in_days > limit for a in self.preventive_actions):
            raise ValueError(f"BR-R1: {self.priority.value} preventive actions must be due within {limit} days")
        # BR-R2: clinical modules need a real patient-safety assessment, not 'N/A'.
        if self.module in CLINICAL_MODULES and self.patient_safety_assessment.strip().lower() in ("n/a", "na", "none"):
            raise ValueError("BR-R2: alert/vital/escalation/notification RCAs need a patient-safety assessment")
        # BR-R3: masking must be confirmed (no staff names, hosts, patient data).
        if not self.data_masking_confirmed:
            raise ValueError("BR-R3: data_masking_confirmed must be true")
        return self


class RCAExpectation(BaseModel):
    """Golden label for the generative step: facts the RCA must contain (scored by coverage + judge)."""
    model_config = ConfigDict(extra="forbid")
    root_cause_category: RootCauseCategory
    must_mention: list[str] = Field(min_length=2, max_length=8)
    must_not_mention: list[str] = Field(default_factory=list)
    reopen_explanation_required: bool = False
