import sqlalchemy as sa
from alembic import op

revision = "0069"
down_revision = "0059"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PRACTICES = "practices"
PAYS_UNTIL = "organization_pays_until"
PROVIDERS = "providers"
LAST_LENGTH, FIRST_LENGTH, SUFFIX_LENGTH = 60, 35, 10
NAME_PARTS = (("last_name", LAST_LENGTH), ("first_name", FIRST_LENGTH), ("name_suffix", SUFFIX_LENGTH))
TITLES = ("dr", "mr", "mrs", "ms", "mx", "jr", "sr", "ii", "iii", "iv")
CREDENTIALS = ("md", "do", "np", "pa", "rn", "cns", "cnm", "dds", "dmd", "dpm", "od", "phd")
PARTICLES = ("da", "de", "del", "della", "den", "der", "di", "du", "la", "le", "st", "van", "von", "mac", "mc")
NOT_A_NAME = frozenset(TITLES + CREDENTIALS + PARTICLES)
READ_NAMES = "SELECT id, name FROM providers ORDER BY id"
FILL_NAMES = "UPDATE providers SET last_name = :last, first_name = :first WHERE id = :id"


def plain_word(word: str) -> bool:
    pieces = word.replace("'", "-").split("-")
    letters = len(pieces) <= 2 and all(piece.isalpha() for piece in pieces)
    return letters and word == word.title() and word.lower() not in NOT_A_NAME


def name_parts(name: str) -> tuple[str, str] | None:
    words = name.split()
    if len(words) != 2 or not all(plain_word(word) for word in words):
        return None
    first, last = words
    return (last, first) if len(last) <= LAST_LENGTH and len(first) <= FIRST_LENGTH else None


def fill_names(bind: sa.Connection) -> int:
    found = [(row_id, name_parts(name)) for row_id, name in bind.execute(sa.text(READ_NAMES)).all()]
    filled = [{"id": row_id, "last": parts[0], "first": parts[1]} for row_id, parts in found if parts]
    for values in filled:
        bind.execute(sa.text(FILL_NAMES), values)
    return len(filled)


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(PRACTICES, sa.Column(PAYS_UNTIL, sa.Date(), nullable=True))
    for column, length in NAME_PARTS:
        op.add_column(PROVIDERS, sa.Column(column, sa.String(length), nullable=True))
    fill_names(op.get_bind())


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    for column, _ in reversed(NAME_PARTS):
        op.drop_column(PROVIDERS, column)
    op.drop_column(PRACTICES, PAYS_UNTIL)
