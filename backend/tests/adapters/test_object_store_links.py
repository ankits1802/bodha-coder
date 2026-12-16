from urllib.parse import parse_qs, urlsplit

import boto3

from app.adapters.object_store import S3ObjectStore
from app.core.config import get_settings

KEY = "practices/p-1/notes/n-1/document.pdf"


async def test_a_note_link_has_s3_tell_the_browser_to_keep_no_copy_and_to_show_the_pdf_in_the_tab():
    client = boto3.client("s3", region_name="us-east-1", aws_access_key_id="testing", aws_secret_access_key="testing")
    store = S3ObjectStore(get_settings().model_copy(update={"s3_bucket": "bodha-test"}), client=client)

    query = parse_qs(urlsplit(await store.signed_url(KEY, seconds=60)).query)

    assert query["response-cache-control"] == ["no-store, private"]
    assert query["response-content-disposition"] == ["inline"]
