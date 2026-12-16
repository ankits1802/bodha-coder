import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, IncompleteReadError
from botocore.stub import Stubber

from app.adapters.object_store import STORE_UNANSWERED, S3ObjectStore, StoreUnavailable
from app.core.config import get_settings
from app.core.errors import Unavailable

BUCKET = "bodha-test"
KEY = "practices/p-1/notes/n-1/document.pdf"
ENDPOINT = "https://s3.us-east-1.amazonaws.com"


def _client():
    return boto3.client("s3", region_name="us-east-1", aws_access_key_id="testing", aws_secret_access_key="testing")


def _store(client) -> S3ObjectStore:
    return S3ObjectStore(get_settings().model_copy(update={"s3_bucket": BUCKET}), client=client)


class Unreachable:
    def get_object(self, **params):
        raise EndpointConnectionError(endpoint_url=ENDPOINT)

    def put_object(self, **params):
        raise EndpointConnectionError(endpoint_url=ENDPOINT)

    def head_object(self, **params):
        raise EndpointConnectionError(endpoint_url=ENDPOINT)


class BrokenBody:
    def read(self) -> bytes:
        raise IncompleteReadError(actual_bytes=10, expected_bytes=100)


class CutOff:
    def get_object(self, **params):
        return {"Body": BrokenBody()}


@pytest.mark.parametrize(("code", "status"), [("SlowDown", 503), ("InternalError", 500), ("RequestTimeout", 400)])
async def test_a_read_the_store_does_not_answer_raises_the_storage_error(code, status):
    client = _client()
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code=code, http_status_code=status)
        with pytest.raises(StoreUnavailable, match=STORE_UNANSWERED) as raised:
            await _store(client).get(KEY)
    assert isinstance(raised.value, Unavailable)
    assert raised.value.__cause__.response["Error"]["Code"] == code


@pytest.mark.parametrize(("code", "status"), [("NoSuchKey", 404), ("AccessDenied", 403)])
async def test_a_missing_or_refused_object_keeps_the_stores_own_error(code, status):
    client = _client()
    with Stubber(client) as stub:
        stub.add_client_error("get_object", service_error_code=code, http_status_code=status)
        with pytest.raises(ClientError) as raised:
            await _store(client).get(KEY)
    assert raised.value.response["Error"]["Code"] == code


async def test_a_write_the_store_does_not_answer_raises_the_storage_error():
    client = _client()
    with Stubber(client) as stub:
        stub.add_client_error("put_object", service_error_code="ServiceUnavailable", http_status_code=503)
        with pytest.raises(StoreUnavailable):
            await _store(client).put(KEY, b"%PDF-1.7", content_type="application/pdf")


async def test_a_store_that_cannot_be_reached_raises_the_storage_error_for_a_read_a_write_and_a_check():
    store = _store(Unreachable())

    with pytest.raises(StoreUnavailable):
        await store.get(KEY)
    with pytest.raises(StoreUnavailable):
        await store.put(KEY, b"%PDF-1.7", content_type="application/pdf")
    with pytest.raises(StoreUnavailable):
        await store.exists(KEY)


async def test_a_document_cut_off_while_it_is_read_raises_the_storage_error():
    with pytest.raises(StoreUnavailable):
        await _store(CutOff()).get(KEY)


async def test_a_check_for_a_missing_object_answers_no():
    client = _client()
    with Stubber(client) as stub:
        stub.add_client_error("head_object", service_error_code="404", http_status_code=404)
        assert await _store(client).exists(KEY) is False
