"""Cloudflare R2, which answers the same calls as Amazon S3."""

from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

PATIENCE = Config(connect_timeout=10, read_timeout=60, retries={"mode": "standard", "total_max_attempts": 5})


class StorageError(Exception):
    pass


class Bucket:
    def __init__(self, endpoint: str, name: str, key_id: str, secret: str):
        if not all((endpoint, name, key_id, secret)):
            raise StorageError("R2 needs an endpoint, a bucket, a key ID and a secret.")
        self._name = name
        try:
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=key_id,
                aws_secret_access_key=secret,
                region_name="auto",
                config=PATIENCE,
            )
        except ValueError as error:
            raise StorageError(f"R2: {error}") from None

    def file_names(self) -> set[str]:
        try:
            pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self._name)
            return {file["Key"] for page in pages for file in page.get("Contents", [])}
        except (BotoCoreError, ClientError) as error:
            raise StorageError(f"R2 did not list its files: {error}") from error

    def save(self, file: Path) -> None:
        """Sends the whole file in one request, which R2 allows up to 5 GB."""
        try:
            with file.open("rb") as body:
                self._client.put_object(Bucket=self._name, Key=file.name, Body=body)
        except (BotoCoreError, ClientError) as error:
            raise StorageError(f"R2 did not save {file.name}: {error}") from error
