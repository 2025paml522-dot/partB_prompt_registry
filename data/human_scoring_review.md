# Human scoring sheet – rca_writer (blind: judge scores hidden)

Score each RCA 1–5 with the rubric below, then write the score in data/human_scores.csv.

```
You grade a Root Cause Analysis (RCA) report for a defect in HEAL RPM, a remote patient monitoring product.
Score 1-5 (integers):
5 = accurate to the engineer's notes, root cause is a real cause (not a symptom) with a logical why-chain,
    preventive actions specific/owned/dated, patient-safety and privacy assessed, fully masked, blameless.
4 = minor omission or vague action; no factual error.
3 = one factual error OR root cause partly a symptom OR weak actions.
2 = several errors or invented facts; actions generic.
1 = wrong root cause, invented events, or leaks client/person data.
```

## R1 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-018",
  "summary": "Caregiver and Client Admin unable to log in",
  "platform": "web",
  "module": "auth_access",
  "priority": "P1",
  "environment": "uat_qa",
  "reopened": false,
  "resolver_team": "Backend",
  "notes": {
    "root_cause_category": "data_model_inconsistency",
    "root_cause": "Set-password flow stored the password hash with a different algorithm from the one login checks. Super Admin was seeded directly, so only invited roles failed.",
    "fix_done": "Unified hashing in the user service; reset passwords for affected test users.",
    "preventive_action": "One service per entity; add DB constraints; data migration review in PRs.",
    "retest_result": "Passed"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-018",
  "title": "Auth access - caregiver and client admin login failure (UAT)",
  "priority": "P1",
  "module": "auth_access",
  "impact": "During UAT, caregivers and client admins could not log in, preventing them from accessing their assigned tasks and client data. No production users were affected.",
  "root_cause": {
    "category": "data_model_inconsistency",
    "statement": "The set-password flow stored the password hash using a different algorithm than the one used during login checks. Super Admin users were seeded directly, so only invited roles failed.",
    "five_whys": [
      "Caregiver and client admin users could not log in.",
      "The login system was rejecting their credentials.",
      "The password hash stored did not match the one being checked during login.",
      "The set-password flow used a different hashing algorithm than the login flow.",
      "The user service was not using a unified hashing mechanism across all user creation and login processes."
    ]
  },
  "fix": "Unified hashing in the user service; reset passwords for affected test users.",
  "retest": "Passed on re-test.",
  "reopen_explanation": null,
  "preventive_actions": [
    {
      "action": "One service per entity; add DB constraints; data migration review in PRs.",
      "owner_team": "Backend",
      "due_in_days": 7
    }
  ],
  "patient_safety_assessment": "No clinical data involved; login failure did not affect patient care or alert systems. UAT only, no patient impact.",
  "privacy_assessment": "No patient or staff data exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________

## R2 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-001",
  "summary": "Account set-up email link opens a page that cannot be found (also for Caregiver and Client Admin)",
  "platform": "web",
  "module": "auth_access",
  "priority": "P2",
  "environment": "uat_qa",
  "reopened": false,
  "resolver_team": "Backend",
  "notes": {
    "root_cause_category": "config_error",
    "root_cause": "Set-password email built the link from the API base URL instead of the web app URL; APP_BASE_URL was not set in the dev config, so the template fell back to the API host.",
    "fix_done": "Added APP_BASE_URL setting and used it in all account emails; re-sent invites to affected users.",
    "preventive_action": "Add environment config checklist and an automated test that opens links in emails.",
    "retest_result": "Passed"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-001",
  "title": "Auth access - account setup email link leads to invalid page (UAT)",
  "priority": "P2",
  "module": "auth_access",
  "impact": "During UAT, users attempting to set up an account via email received a link that pointed to a non-existent page, preventing them from completing the registration process. No production users were affected.",
  "root_cause": {
    "category": "config_error",
    "statement": "The set-password email built the link using the API base URL instead of the web app URL, and the APP_BASE_URL was not set in the dev config, so the template defaulted to the API host.",
    "five_whys": [
      "The account setup email link opened a page that could not be found.",
      "The email used a URL that pointed to an incorrect endpoint.",
      "The URL was constructed using the API base URL instead of the web app URL.",
      "The email template did not use the APP_BASE_URL environment variable.",
      "The APP_BASE_URL was not configured in the dev environment."
    ]
  },
  "fix": "Added the APP_BASE_URL setting and updated the email templates to use this value for all account-related links. Resent invites to affected users.",
  "retest": "Passed on re-test.",
  "reopen_explanation": null,
  "preventive_actions": [
    {
      "action": "Add environment config checklist and an automated test that opens links in emails",
      "owner_team": "Backend",
      "due_in_days": 7
    }
  ],
  "patient_safety_assessment": "No clinical data or patient safety impact; the issue affected only account setup functionality, which does not directly impact care or alerts.",
  "privacy_assessment": "No patient or staff data was exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________

## R3 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-030",
  "summary": "Vital history shows wrong time",
  "platform": "web",
  "module": "vitals_thresholds",
  "priority": "P1",
  "environment": "uat_qa",
  "reopened": false,
  "resolver_team": "Backend",
  "notes": {
    "root_cause_category": "timezone_handling",
    "root_cause": "Readings are stored in UTC but the history page displayed them without the client's timezone offset (5h30m shift for IST).",
    "fix_done": "History, alerts and charts convert using the client timezone setting.",
    "preventive_action": "Store UTC, convert in one shared formatter; test with non-IST timezone.",
    "retest_result": "Passed"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-030",
  "title": "Vitals thresholds - vital history shows wrong time (UAT)",
  "priority": "P1",
  "module": "vitals_thresholds",
  "impact": "During UAT, users viewed vital history with incorrect timestamps due to missing timezone conversion. This could have led to misinterpretation of vital data, though no production data was affected.",
  "root_cause": {
    "category": "timezone_handling",
    "statement": "Readings are stored in UTC but the history page displayed them without the client's timezone offset (5h30m shift for IST).",
    "five_whys": [
      "Vital history showed wrong time.",
      "The history page displayed timestamps without applying the client's timezone offset.",
      "The system stored readings in UTC but did not convert them to the client's local timezone during display.",
      "The conversion logic was missing for non-IST timezones.",
      "The timezone handling was not implemented in the history page rendering."
    ]
  },
  "fix": "History, alerts and charts now convert timestamps using the client's timezone setting.",
  "retest": "Passed on re-test.",
  "reopen_explanation": null,
  "preventive_actions": [
    {
      "action": "Store UTC, convert in one shared formatter; test with non-IST timezone.",
      "owner_team": "Backend",
      "due_in_days": 7
    }
  ],
  "patient_safety_assessment": "No clinical data involved; vital history timestamps could have been misinterpreted, but no patient impact occurred as this was limited to UAT.",
  "privacy_assessment": "No patient or staff data exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________

## R4 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-023",
  "summary": "Assign caregiver: newly created caregiver not listed",
  "platform": "web",
  "module": "resident_management",
  "priority": "P1",
  "environment": "uat_qa",
  "reopened": true,
  "resolver_team": "Web frontend",
  "notes": {
    "root_cause_category": "state_not_refreshed",
    "root_cause": "Caregiver list was cached in app state at login. First fix refreshed on page open, but the cache service still served old data.",
    "fix_done": "Caregiver cache invalidated whenever a caregiver is created or edited.",
    "preventive_action": "Invalidate cached lists on create/update; add regression test.",
    "retest_result": "Failed first re-test; passed second"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-023",
  "title": "Resident management - newly created caregiver not listed (UAT)",
  "priority": "P1",
  "module": "resident_management",
  "impact": "During UAT, caregivers assigned to residents could not be seen in the caregiver list, leading to confusion and potential assignment errors. No production data affected.",
  "root_cause": {
    "category": "state_not_refreshed",
    "statement": "The caregiver list was cached in app state at login. The first fix refreshed on page open, but the cache service still served old data.",
    "five_whys": [
      "Newly created caregivers were not listed in the resident management screen.",
      "The caregiver list was retrieved from a cached state instead of the latest data.",
      "The cache service was not invalidated when a caregiver was created or edited.",
      "The initial fix only refreshed the list on page open, not during data retrieval.",
      "The cache service was not properly synchronized with the backend data source."
    ]
  },
  "fix": "Caregiver cache invalidated whenever a caregiver is created or edited.",
  "retest": "Failed first re-test; passed second.",
  "reopen_explanation": "The first fix only refreshed the list on page open, but the cache service still served old data during subsequent interactions.",
  "preventive_actions": [
    {
      "action": "Invalidate cached lists on create/update; add regression test.",
      "owner_team": "Web frontend",
      "due_in_days": 7
    }
  ],
  "patient_safety_assessment": "No clinical data involved; caregiver assignment does not affect alerts or vitals. UAT only, no patient impact.",
  "privacy_assessment": "No patient or staff data exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________

## R5 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-043",
  "summary": "Device status: matching data not shown",
  "platform": "web",
  "module": "devices",
  "priority": "P1",
  "environment": "uat_qa",
  "reopened": false,
  "resolver_team": "Backend",
  "notes": {
    "root_cause_category": "query_filter_bug",
    "root_cause": "Device status filter compared case-sensitive strings (online vs Online), so filtered lists came back empty.",
    "fix_done": "Statuses normalised to an enum in API and UI.",
    "preventive_action": "Add API tests for each filter and count, including inactive and deleted records.",
    "retest_result": "Passed"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-043",
  "title": "Devices - device status filter not showing matching data (UAT)",
  "priority": "P1",
  "module": "devices",
  "impact": "During UAT, users could not see devices with status 'Online' when filtering for 'online', as the filter was case-sensitive. This led to incomplete device visibility and potential mismanagement of device status tracking. No production data affected.",
  "root_cause": {
    "category": "query_filter_bug",
    "statement": "The device status filter compared case-sensitive strings (e.g. 'online' vs 'Online'), so filtered lists came back empty.",
    "five_whys": [
      "Device status filter did not show matching data.",
      "The filter compared case-sensitive strings (e.g. 'online' vs 'Online').",
      "The API endpoint did not normalise status values to a consistent format.",
      "The UI used the raw status string without normalisation."
    ]
  },
  "fix": "Device statuses are now normalised to an enum in both the API and UI, ensuring case-insensitive matching.",
  "retest": "Passed on re-test.",
  "reopen_explanation": null,
  "preventive_actions": [
    {
      "action": "Add API tests for every filter and count, including inactive and deleted records",
      "owner_team": "Backend",
      "due_in_days": 7
    }
  ],
  "patient_safety_assessment": "No clinical data involved; device status tracking does not affect alerts or vitals. UAT only, no patient impact.",
  "privacy_assessment": "No patient or staff data exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________

## R6 — qwen3:8b (run 20261203-183726_json)

**Input facts**

```json
{
  "issue_ref": "RPM-057",
  "summary": "Profile picture set by Super Admin not visible after Client Admin / Caregiver login",
  "platform": "web",
  "module": "user_management",
  "priority": "P2",
  "environment": "uat_qa",
  "reopened": false,
  "resolver_team": "Backend",
  "notes": {
    "root_cause_category": "access_control",
    "root_cause": "Image uploaded by Super Admin was stored in the uploader's tenant folder, which the client user could not read.",
    "fix_done": "Images stored per owner user; access checked against the owner's client.",
    "preventive_action": "Tenant access tests for files and records.",
    "retest_result": "Passed"
  }
}
```

**RCA written by the model**

```json
{
  "issue_ref": "RPM-057",
  "title": "User Management - Profile picture not visible after Super Admin upload (UAT)",
  "priority": "P2",
  "module": "user_management",
  "impact": "During UAT, Client Admins and Caregivers could not see profile pictures set by Super Admins, leading to confusion about user identity. No production data affected.",
  "root_cause": {
    "category": "access_control",
    "statement": "The image uploaded by Super Admin was stored in the uploader's tenant folder, which the client user could not read.",
    "five_whys": [
      "Profile picture set by Super Admin was not visible to Client Admin or Caregiver.",
      "The image was stored in a folder the client user could not access.",
      "The folder was tied to the Super Admin's tenant, not the client user's.",
      "The file access was not checked against the owner's client.",
      "The system stored images per owner user without verifying access rights."
    ]
  },
  "fix": "Images are now stored per owner user, and access is checked against the owner's client.",
  "retest": "Passed on re-test.",
  "reopen_explanation": null,
  "preventive_actions": [
    {
      "action": "Tenant access tests for files and records",
      "owner_team": "Backend",
      "due_in_days": 14
    }
  ],
  "patient_safety_assessment": "No clinical data involved; user profile pictures do not affect alerts or vitals. UAT only, no patient impact.",
  "privacy_assessment": "No patient or staff data exposed.",
  "data_masking_confirmed": true
}
```

Your score (1–5): ____   Notes: ______________________
