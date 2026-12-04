"""Prompt 1 – issue_normaliser: raw QA log line -> structured issue."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import NON_DEFECT_TYPES, IssueType, Module, Platform

REF = r"^RPM-\d{3}[a-z]?$"


class NormaliserInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=REF)
    source_doc: str = Field(min_length=3, max_length=120, description="which QA log / test round")
    raw_text: str = Field(min_length=5, max_length=6000, description="tester's note exactly as logged")


class NormalisedIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_ref: str = Field(pattern=REF)
    platform: Platform
    role_area: str = Field(min_length=3, max_length=40, description="user role / area the tester was in")
    module: Module
    issue_type: IssueType
    summary: str = Field(min_length=10, max_length=200, description="one neutral sentence, no names")
    is_defect: bool
    multiple_issues: bool = Field(description="true if the note mixes more than one issue")
    missing_information: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def rules(self):
        # BR-N1: questions, change requests and 'not tested' notes are not defects; everything else is.
        if (self.issue_type in NON_DEFECT_TYPES) == self.is_defect:
            raise ValueError("BR-N1: is_defect must be false exactly for question / change_request / not_tested")
        # BR-N2: if the platform is not stated it must be listed as missing information.
        if self.platform == "unspecified" and "platform" not in self.missing_information:
            raise ValueError("BR-N2: platform 'unspecified' must appear in missing_information")
        return self
