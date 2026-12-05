from app.models import PRACTICE_MEMBER_ROLES

PRACTICE_ROLES = PRACTICE_MEMBER_ROLES
HQ_ROLE = "hq"
HQ = (HQ_ROLE,)
ORGANIZATION_ROLE = "organization"
ALWAYS_TWO_STEP = (HQ_ROLE, ORGANIZATION_ROLE)
ADMIN_ROLE = "admin"
ADMINS = (ADMIN_ROLE,)
PLAN_MANAGERS = ADMINS
UPLOADERS = PRACTICE_ROLES
NOTE_KEEPERS = ("admin", "coder")
NOTE_READERS = ("admin", "coder", "cdi", "compliance", "biller")
DECIDERS = ("admin", "coder", "cdi", "compliance")
APPROVERS = ("admin", "coder", "compliance")
ASKERS = ("admin", "coder", "cdi")
QUERY_SENDERS = ("admin", "coder", "cdi", "compliance")
ASSIGNERS = ("admin", "coder", "cdi")
COMPLIANCE = ("admin", "compliance")
BILLERS = ("admin", "biller")
PAYER_SETTERS = ("admin", "coder", "biller")
INSIGHT_READERS = ("admin", "compliance", "viewer")
INVITABLE_ROLES = PRACTICE_ROLES
REQUEST_MANAGERS = QUERY_SENDERS
ROLE_TITLES = {
    "admin": "Admin",
    "coder": "Coder",
    "cdi": "CDI specialist",
    "compliance": "Compliance",
    "biller": "Biller",
    "viewer": "Viewer",
}
