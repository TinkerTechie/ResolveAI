from moto import mock_aws
from app import media


@mock_aws
def test_object_roundtrip(monkeypatch):
    monkeypatch.setenv("S3_ENDPOINT", "https://s3.amazonaws.com")
    monkeypatch.setenv("BUCKET", "resolve-private")
    monkeypatch.setenv("MINIO_ROOT_PASSWORD", "sandbox-password")
    media.store("test", b"payload")
    assert media.store("test") == b"payload"
