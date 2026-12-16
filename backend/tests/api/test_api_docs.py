from app.main import ApiDocs, api_docs

DOCS_PAGE = "/api/docs"
SCHEMA = "/api/openapi.json"


def test_the_docs_page_and_schema_are_published_only_in_development():
    assert api_docs("development") == ApiDocs(DOCS_PAGE, SCHEMA)
    assert api_docs("staging") == ApiDocs(None, None)
    assert api_docs("production") == ApiDocs(None, None)


async def test_a_deployed_api_answers_neither_the_docs_page_nor_the_schema(harness):
    for path in (DOCS_PAGE, SCHEMA):
        answered = await harness.client.get(path)
        assert answered.status_code == 404, path
