"""Shared vocabularies for HEAL RPM defect triage.

Values come from the HEAL RPM QA/UAT issue catalogue (data/issue_catalogue.csv, 123 issues) and
registry/business_rules.yaml. Keep these lists and the rules file in sync.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal


class Priority(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


Platform = Literal["web", "mobile", "unspecified"]

Module = Literal["auth_access", "user_management", "client_management", "list_master", "resident_management",
                 "facility_structure", "vitals_thresholds", "alerts", "escalations", "notifications", "broadcast",
                 "devices", "medication", "dashboard_reporting", "ui_layout"]

IssueType = Literal["functional_bug", "data_integrity", "validation", "permissions", "performance", "ui_cosmetic",
                    "ux_feedback", "feature_gap", "change_request", "question", "not_tested"]

AssignedTeam = Literal["Senior Developer", "Junior Developer", "UI/UX team", "Backend team", "Team Leader"]

ResolverTeam = Literal["Backend", "Web frontend", "Mobile app", "Product / TL"]

Disposition = Literal["fixed", "not_a_bug", "by_design", "feature_not_built", "duplicate",
                      "needs_clarification", "open"]

RootCauseCategory = Literal["config_error", "missing_validation", "missing_feature", "query_filter_bug",
                            "ui_styling", "ui_logic", "role_permission_mapping", "performance",
                            "state_not_refreshed", "state_not_persisted", "data_model_inconsistency",
                            "api_contract_mismatch", "timezone_handling", "missing_feedback", "error_handling",
                            "access_control", "hardcoded_values", "wrong_label", "asset_outdated",
                            "requirement_gap", "other"]

NON_DEFECT_TYPES = {"question", "change_request", "not_tested"}

# --- business rules shared by several schemas (source: registry/business_rules.yaml) ---------------
ASSIGNEE_BY_PRIORITY = {"P1": {"Senior Developer"}, "P2": {"Junior Developer"},
                        "P3": {"UI/UX team", "Backend team", "Junior Developer"}, "P4": {"Team Leader"}}
SLA_HOURS = {"P1": 24, "P2": 48, "P3": 120, "P4": 48}          # P4 = Team Leader re-triage window (CONFIRM)
CLINICAL_MODULES = {"alerts", "vitals_thresholds", "escalations", "notifications"}
CLINICAL_DEFECT_TYPES = {"functional_bug", "data_integrity"}
NO_RCA_DISPOSITIONS = {"not_a_bug", "by_design", "feature_not_built", "duplicate", "needs_clarification"}
NEXT_ACTION = {"not_a_bug": "close_with_explanation", "by_design": "answer_reporter",
               "feature_not_built": "move_to_backlog", "duplicate": "link_to_original",
               "needs_clarification": "ask_reporter", "open": "keep_open"}
