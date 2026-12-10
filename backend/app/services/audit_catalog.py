"""Human-readable catalog of every action the system writes to the audit log.

The audit log stores raw action codes (``LETTER_GENERATED``). The viewer needs a readable label, a category to group and filter by,
and a flag for events an administrator should notice (failed sign-ins, revocations, role changes...). Actions that are not listed
here (e.g. added later) still show up: they fall into the ``other`` category with a prettified label.
"""

CATEGORIES: dict[str, str] = {
    "security": "Sign-in & security",
    "access": "Accounts & access",
    "requests": "Requests",
    "documents": "Documents",
    "people": "People & companies",
    "templates": "Templates",
    "system": "Settings & system",
    "other": "Other",
}

# action -> (category, label, needs_attention)
CATALOG: dict[str, tuple[str, str, bool]] = {
    "LOGIN": ("security", "Signed in", False),
    "LOGOUT": ("security", "Signed out", False),
    "LOGIN_FAILED": ("security", "Failed sign-in", True),
    "LOGIN_BLOCKED_DISABLED": ("security", "Sign-in blocked (disabled account)", True),
    "PASSWORD_CHANGED": ("security", "Changed password", False),
    "PASSWORD_RESET": ("security", "Password reset by an admin", True),
    "USER_CREATED": ("access", "Created a user", False),
    "USERNAME_CHANGED": ("access", "Changed a username", False),
    "ROLE_CHANGED": ("access", "Changed a role", True),
    "ACCOUNT_ENABLED": ("access", "Enabled an account", False),
    "ACCOUNT_DISABLED": ("access", "Disabled an account", True),
    "SESSIONS_REVOKED": ("access", "Signed an account out everywhere", True),
    "LETTER_REQUESTED": ("requests", "Submitted a request", False),
    "LETTER_BATCH_SUBMITTED": ("requests", "Submitted a batch of requests", False),
    "REQUEST_REVIEW_STARTED": ("requests", "Started reviewing a request", False),
    "REQUEST_APPROVED": ("requests", "Approved a request", False),
    "REQUEST_REJECTED": ("requests", "Rejected a request", False),
    "REQUEST_CANCELLED": ("requests", "Cancelled a request", False),
    "REQUEST_EDITED": ("requests", "Edited a request", False),
    "COMPANY_ASSIGNED": ("requests", "Assigned company & template", False),
    "REGENERATION_REQUESTED": ("requests", "Requested regeneration", False),
    "LETTER_GENERATED": ("documents", "Generated a document", False),
    "PAYSLIP_BATCH_GENERATED": ("documents", "Generated payslips", False),
    "LETTER_BATCH_GENERATED": ("documents", "Generated documents in a batch", False),
    "LETTER_REGENERATED": ("documents", "Regenerated a document", False),
    "LETTER_REVOKED": ("documents", "Revoked a document", True),
    "LETTER_DELETED": ("documents", "Permanently deleted a document", True),
    "LETTER_VIEWED": ("documents", "Viewed a document", False),
    "LETTER_DOWNLOADED": ("documents", "Downloaded a document", False),
    "EMPLOYEE_CREATED": ("people", "Added an employee", False),
    "EMPLOYEES_IMPORTED": ("people", "Imported employees from a file", False),
    "EMPLOYEES_EXPORTED": ("people", "Exported the employee list", False),
    "EMPLOYEES_EXPORTED_PERSONAL": ("people", "Exported employees with personal data", True),
    "EMPLOYEE_UPDATED": ("people", "Updated an employee", False),
    "TERM_CREATED": ("people", "Added an employment term", False),
    "TERM_UPDATED": ("people", "Updated an employment term", False),
    "CONSULTANCY_CREATED": ("people", "Created a consultancy", False),
    "CONSULTANCY_UPDATED": ("people", "Updated a consultancy", False),
    "CONSULTANCY_PROFILE_UPDATED": ("people", "Consultancy edited its profile", False),
    "PAYMENT_SUBMITTED": ("people", "Submitted a registration payment (UTR)", False),
    "PAYMENT_RECORDED": ("people", "Recorded a registration payment", True),
    "PAYMENT_APPROVED": ("people", "Approved a registration payment", False),
    "PAYMENT_REJECTED": ("people", "Rejected a registration payment", False),
    "COMPANY_CREATED": ("people", "Created a company", False),
    "COMPANY_UPDATED": ("people", "Updated a company", False),
    "TEMPLATE_UPLOADED": ("templates", "Uploaded a template", False),
    "TEMPLATE_UPDATED": ("templates", "Updated a template", False),
    "TEMPLATE_PREVIEWED_WITH_EMPLOYEE": ("templates", "Previewed a template with employee data", False),
    "SETTINGS_UPDATED": ("system", "Changed settings", True),
    "SITE_CONTENT_UPDATED": ("system", "Changed website pricing or information", False),
    "INQUIRY_UPDATED": ("system", "Updated a registration message", False),
    "INQUIRY_DELETED": ("system", "Deleted a registration message", False),
    "SYSTEM_PDF_TEST": ("system", "Ran the PDF test", False),
    "AUDIT_EXPORTED": ("system", "Exported the activity log", True),
    "REPORT_EXPORTED": ("system", "Exported a report", False),
}


def describe(action: str) -> tuple[str, str, bool]:
    """(category, label, needs_attention) for any action code."""
    known = CATALOG.get(action)
    if known:
        return known
    return "other", action.replace("_", " ").capitalize(), False


def actions_in(category: str) -> list[str]:
    return [a for a, (c, _l, _n) in CATALOG.items() if c == category]


def attention_actions() -> list[str]:
    return [a for a, (_c, _l, n) in CATALOG.items() if n]
