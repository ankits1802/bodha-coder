import pytest
from sqlalchemy.dialects import postgresql

from app.services.upload_runs import EARLIER, in_batch

LIST_OF_BATCH_IDS = "notes.batch_id IN (SELECT batches.id"


@pytest.mark.parametrize("batch", ["0f6d2b8e-1c4a-4e7b-9a3d-2b5c8e1f4a70", EARLIER])
def test_a_note_is_matched_to_a_batch_by_its_batch_id_against_a_list_that_never_reads_the_note(batch):
    sql = str(in_batch("practice-1", batch).compile(dialect=postgresql.dialect()))

    assert sql.startswith(LIST_OF_BATCH_IDS)
    assert "notes." not in sql.removeprefix(LIST_OF_BATCH_IDS)
