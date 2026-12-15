from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from botocore.stub import Stubber

from backend.config import ObjectStorageSettings
from backend.snapshots import S3SnapshotStore, connect_snapshot_store

SETTINGS = ObjectStorageSettings(
    endpoint="http://object-storage.internal:8333",
    public_endpoint="http://127.0.0.1:8333",
    bucket="snapshots",
    access_key="test-access-key",
    secret_key="test-secret-key",
)
JPEG = b"\xff\xd8\xff\xe0generated-test-bytes"
KEY = "events/gate-devices/1/0b1c6f9e-4f0e-4a43-9a52-6f7b9e2f1c11.jpg"


def private_put(key: str) -> dict[str, object]:
    return {"Bucket": "snapshots", "Key": key, "Body": JPEG, "ContentType": "image/jpeg"}


def test_save_uploads_a_private_jpeg_to_the_internal_endpoint():
    store = connect_snapshot_store(SETTINGS)
    assert store.uploader.meta.endpoint_url == SETTINGS.endpoint
    with Stubber(store.uploader) as uploader:
        uploader.add_response("put_object", {}, private_put(KEY))
        store.save(KEY, JPEG)
        uploader.assert_no_pending_responses()


def test_save_creates_the_bucket_when_it_is_missing():
    store = connect_snapshot_store(SETTINGS)
    with Stubber(store.uploader) as uploader:
        uploader.add_client_error("put_object", "NoSuchBucket", http_status_code=404)
        uploader.add_response("create_bucket", {}, {"Bucket": "snapshots"})
        uploader.add_response("put_object", {}, private_put(KEY))
        store.save(KEY, JPEG)
        uploader.assert_no_pending_responses()


def test_delete_removes_the_object_through_the_internal_endpoint():
    store = connect_snapshot_store(SETTINGS)
    with Stubber(store.uploader) as uploader:
        uploader.add_response("delete_object", {}, {"Bucket": "snapshots", "Key": KEY})
        store.delete(KEY)
        uploader.assert_no_pending_responses()


def test_signed_url_is_a_short_lived_signature_on_the_public_endpoint():
    store: S3SnapshotStore = connect_snapshot_store(SETTINGS)
    url = store.signed_url_for(KEY, timedelta(minutes=5))
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    assert f"{parts.scheme}://{parts.netloc}" == SETTINGS.public_endpoint
    assert parts.path == f"/snapshots/{KEY}"
    assert query["X-Amz-Expires"] == ["300"]
    assert query["X-Amz-Signature"][0]
    assert query["X-Amz-Credential"][0].startswith("test-access-key/")
