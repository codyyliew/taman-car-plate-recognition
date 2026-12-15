from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Protocol

import boto3
from botocore.client import BaseClient, Config
from botocore.exceptions import ClientError
from fastapi import Depends, Request

from backend.config import ObjectStorageSettings

SNAPSHOT_CONTENT_TYPE = "image/jpeg"


class SnapshotStore(Protocol):
    def save(self, key: str, jpeg: bytes) -> None: ...

    def delete(self, key: str) -> None: ...

    def signed_url_for(self, key: str, lifetime: timedelta) -> str: ...


def is_missing_bucket(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") == "NoSuchBucket"


@dataclass(frozen=True)
class S3SnapshotStore:
    uploader: BaseClient
    signer: BaseClient
    bucket: str

    def put(self, key: str, jpeg: bytes) -> None:
        self.uploader.put_object(
            Bucket=self.bucket, Key=key, Body=jpeg, ContentType=SNAPSHOT_CONTENT_TYPE
        )

    def save(self, key: str, jpeg: bytes) -> None:
        try:
            self.put(key, jpeg)
        except ClientError as error:
            if not is_missing_bucket(error):
                raise
            self.uploader.create_bucket(Bucket=self.bucket)
            self.put(key, jpeg)

    def delete(self, key: str) -> None:
        self.uploader.delete_object(Bucket=self.bucket, Key=key)

    def signed_url_for(self, key: str, lifetime: timedelta) -> str:
        return self.signer.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=int(lifetime.total_seconds()),
        )


def s3_client(settings: ObjectStorageSettings, endpoint: str) -> BaseClient:
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=settings.region,
        aws_access_key_id=settings.access_key,
        aws_secret_access_key=settings.secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def connect_snapshot_store(settings: ObjectStorageSettings) -> S3SnapshotStore:
    return S3SnapshotStore(
        uploader=s3_client(settings, settings.endpoint),
        signer=s3_client(settings, settings.public_endpoint),
        bucket=settings.bucket,
    )


def snapshot_store_of(request: Request) -> SnapshotStore:
    return request.app.state.snapshot_store


StoredSnapshots = Annotated[SnapshotStore, Depends(snapshot_store_of)]
