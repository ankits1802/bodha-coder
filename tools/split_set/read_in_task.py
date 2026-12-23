import asyncio
import io
import json
import logging
import sys
import zipfile
from types import SimpleNamespace

from app.adapters import documents
from app.adapters.file_readers import build_file_reader
from app.adapters.gemini import GeminiClient
from app.adapters.object_store import S3ObjectStore
from app.adapters.ocr_readers import build_page_reader
from app.ai.file_fields import FieldLists, FileText, file_fields_request, read_file_fields
from app.core.config import get_settings
from app.models import utcnow
from app.services.several_notes import needs_split
from app.services.source_boundaries import proposed_split
from app.services.source_reads import _read_windows

AT_ONCE = 8


async def flagged(reader, pdf):
    texts = await documents.page_texts(pdf)
    file = FileText("Notes.pdf", texts)
    request = file_fields_request(file, FieldLists())
    reply = await reader.generate(request.prompt, schema=request.schema, system=request.system)
    answer = read_file_fields(reply.text, file)
    return None if answer is None else needs_split(answer, texts)


async def read(case, pdf, deps, reader):
    windows = await _read_windows(deps, pdf)
    split = proposed_split([window.pages for window in windows], today=utcnow().date())
    replies = [reply for window in windows for reply in window.replies]
    return {
        "id": case["id"],
        "notes": [list(note.pages) for note in split.notes],
        "problems": sorted({problem for note in split.notes for problem in note.problems}),
        "flagged": await flagged(reader, pdf),
        "tokens": [sum(reply.input_tokens for reply in replies), sum(reply.output_tokens for reply in replies)],
    }


async def main(sent, answered):
    logging.disable(logging.INFO)
    settings = get_settings()
    store, reader = S3ObjectStore(settings), build_file_reader(settings)
    deps = SimpleNamespace(client=GeminiClient(settings), pages=build_page_reader(settings))
    slots = asyncio.Semaphore(AT_ONCE)
    archive = zipfile.ZipFile(io.BytesIO(await store.get(sent)))

    async def one(case):
        async with slots:
            try:
                return await read(case, archive.read(f"{case['id']}.pdf"), deps, reader)
            except Exception as error:
                return {"id": case["id"], "error": type(error).__name__}

    found = await asyncio.gather(*(one(case) for case in json.loads(archive.read("cases.json"))))
    await store.put(answered, json.dumps(found).encode(), content_type="application/json")
    print("PROBE read", len(found), "failed", sum("error" in row for row in found))


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
