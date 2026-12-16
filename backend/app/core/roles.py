from app.models.accounts import PRACTICE_MEMBER_ROLES, PROVIDER_ROLE, STAFF_MEMBER_ROLES

STAFF_ROLES = STAFF_MEMBER_ROLES
PRACTICE_ROLES = PRACTICE_MEMBER_ROLES
PROVIDERS = (PROVIDER_ROLE,)
HQ_ROLE = "hq"
HQ = (HQ_ROLE,)
ORGANIZATION_ROLE = "organization"
INVITEE_ROLE = "invitee"
ALWAYS_TWO_STEP = (HQ_ROLE, ORGANIZATION_ROLE)
ADMIN_ROLE = "admin"
ADMINS = (ADMIN_ROLE,)
CODER_ROLE = "coder"
PLAN_MANAGERS = ADMINS
UPLOADERS = STAFF_ROLES
NOTE_KEEPERS = ("admin", "coder")
NOTE_READERS = ("admin", "coder", "cdi", "compliance", "biller")
INBOX_READERS = (*NOTE_READERS, PROVIDER_ROLE)
DECIDERS = ("admin", "coder", "cdi", "compliance")
APPROVERS = ("admin", "coder", "compliance")
ASKERS = ("admin", "coder", "cdi")
QUERY_SENDERS = ("admin", "coder", "cdi", "compliance")
ASSIGNERS = ("admin", "coder", "cdi")
COMPLIANCE = ("admin", "compliance")
AUDITORS = APPROVERS
AUDIT_REVIEWERS = APPROVERS
VISIT_LEVEL_READERS = COMPLIANCE
BILLERS = ("admin", "biller")
PAYER_SETTERS = ("admin", "coder", "biller")
INSIGHT_READERS = ("admin", "compliance", "viewer")
INVITABLE_ROLES = STAFF_ROLES
REQUEST_MANAGERS = QUERY_SENDERS
ROLE_TITLES = {
    "admin": "Admin",
    "coder": "Coder",
    "cdi": "CDI specialist",
    "compliance": "Compliance",
    "biller": "Biller",
    "viewer": "Viewer",
    PROVIDER_ROLE: "Provider",
}
