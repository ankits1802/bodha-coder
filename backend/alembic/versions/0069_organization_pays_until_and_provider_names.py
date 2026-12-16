import sqlalchemy as sa
from alembic import op

revision = "0069"
down_revision = "0062"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PRACTICES = "practices"
PAYS_UNTIL = "organization_pays_until"
PROVIDERS = "providers"
LAST_LENGTH, FIRST_LENGTH, SUFFIX_LENGTH = 60, 35, 10
NAME_PARTS = (("last_name", LAST_LENGTH), ("first_name", FIRST_LENGTH), ("name_suffix", SUFFIX_LENGTH))
TITLES = ("Dr", "Mr", "Mrs", "Ms", "Mx")
SUFFIXES = ("Jr", "Sr", "II", "III", "IV")
DOCTORS = ("MD", "DO", "MBBS", "PhD", "DPM", "DMD", "DDS", "OD", "DC", "PharmD", "PsyD", "MPH")
NURSES = ("NP", "NP-C", "RN", "BSN", "MSN", "APRN", "FNP", "FNP-C", "FNP-BC", "AGNP", "AGNP-C", "ANP", "PNP", "DNP")
OTHERS = ("CNM", "CNS", "CRNA", "PA", "PA-C", "LCSW", "FACP", "FAAP", "FAAFP", "FACS", "FACC")
CREDENTIALS = DOCTORS + NURSES + OTHERS
PARTICLES = frozenset(
    ("da", "de", "del", "della", "den", "der", "di", "du", "la", "le", "st", "van", "von", "mac", "mc")
)
NOT_A_NAME = frozenset(word.lower() for word in TITLES + SUFFIXES + CREDENTIALS)
COMMA = ","
READ_NAMES = "SELECT id, name FROM providers ORDER BY id"
FILL_NAMES = "UPDATE providers SET last_name = :last, first_name = :first, name_suffix = :suffix WHERE id = :id"


def known(word: str, forms: tuple[str, ...]) -> str | None:
    bare = word.replace(".", "")
    return next((form for form in forms if bare == form or (bare.isupper() and bare == form.upper())), None)


def plain_word(word: str) -> bool:
    pieces = word.replace("'", "-").split("-")
    letters = len(pieces) <= 2 and all(piece.isalpha() for piece in pieces)
    return letters and word == word.title() and word.lower() not in NOT_A_NAME


def initial(word: str) -> bool:
    bare = word.removesuffix(".")
    return len(bare) == 1 and bare.isalpha() and bare.isupper()


def without_last(words: list[str]) -> list[str]:
    kept = words[:-1]
    return kept[:-1] if kept[-1:] == [COMMA] else kept


def name_words(name: str) -> tuple[list[str], str | None]:
    words = name.replace(COMMA, f" {COMMA} ").split()
    if words and known(words[0], TITLES):
        words = words[1:]
    while words and known(words[-1], CREDENTIALS):
        words = without_last(words)
    suffix = known(words[-1], SUFFIXES) if words else None
    return (without_last(words) if suffix else words), suffix


def name_parts(name: str) -> tuple[str, str, str | None] | None:
    words, suffix = name_words(name)
    if len(words) == 3 and initial(words[1]):
        words = [words[0], words[2]]
    if len(words) != 2 or not all(plain_word(word) for word in words) or words[0].lower() in PARTICLES:
        return None
    first, last = words
    return (last, first, suffix) if len(last) <= LAST_LENGTH and len(first) <= FIRST_LENGTH else None


def fill_names(bind: sa.Connection) -> int:
    found = [(row_id, name_parts(name)) for row_id, name in bind.execute(sa.text(READ_NAMES)).all()]
    filled = [
        {"id": row_id, "last": parts[0], "first": parts[1], "suffix": parts[2]} for row_id, parts in found if parts
    ]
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
