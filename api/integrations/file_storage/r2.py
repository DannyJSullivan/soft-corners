"""Cloudflare R2, which answers the same calls as Amazon S3."""

import time
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from inventory.ports import StoredFile
from shared.errors import Unavailable

PATIENCE = Config(
    connect_timeout=10,
    read_timeout=60,
    retries={"mode": "standard", "total_max_attempts": 5},
    signature_version="s3v4",
)
# In seconds.
UPLOAD_LINK = 5 * 60
VIEW_LINK = 15 * 60
SAME_LINK = 5 * 60  # a page that loads again gets the same links, so the browser still has the pictures
AT_ONCE = 1000  # the most files that one call deletes


class StorageError(Unavailable):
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
        self._view_link = lru_cache(maxsize=10_000)(self._new_view_link)

    def file_names(self) -> set[str]:
        return {file["Key"] for file in self._list()}

    def files(self, folder: str) -> dict[str, datetime]:
        """The name of every file in a folder, and when it was saved."""
        return {file["Key"]: file["LastModified"] for file in self._list(Prefix=f"{folder}/")}

    def size(self) -> int:
        """The bytes of every file together."""
        return sum(file["Size"] for file in self._list())

    def _list(self, **which) -> Iterator[dict]:
        with _asking("list its files"):
            for page in self._client.get_paginator("list_objects_v2").paginate(Bucket=self._name, **which):
                yield from page.get("Contents", [])

    def save(self, file: Path) -> None:
        """Sends the whole file in one request, which R2 allows up to 5 GB."""
        with _asking(f"save {file.name}"), file.open("rb") as body:
            self._client.put_object(Bucket=self._name, Key=file.name, Body=body)

    def save_file(self, name: str, body: bytes) -> None:
        with _asking(f"save {name}"):
            self._client.put_object(Bucket=self._name, Key=name, Body=body)

    def save_photo(self, name: str, body: bytes) -> None:
        with _asking(f"save {name}"):
            self._client.put_object(Bucket=self._name, Key=name, Body=body, ContentType="image/jpeg")

    def read(self, name: str) -> StoredFile | None:
        with _asking(f"send {name}"):
            try:
                found = self._client.get_object(Bucket=self._name, Key=name)
            except self._client.exceptions.NoSuchKey:
                return None
            return StoredFile(name, found["ETag"], found["Body"].read())

    def move(self, file: StoredFile, name: str) -> None:
        """Fails when the file is no longer the one that was read."""
        with _asking(f"move {file.name}"):
            self._client.copy_object(
                Bucket=self._name,
                Key=name,
                CopySource={"Bucket": self._name, "Key": file.name},
                CopySourceIfMatch=file.tag,
            )
            self._client.delete_object(Bucket=self._name, Key=file.name)

    def delete(self, names: Collection[str]) -> None:
        """A file that isn't there is no problem."""
        names = list(names)
        for start in range(0, len(names), AT_ONCE):
            files = [{"Key": name} for name in names[start : start + AT_ONCE]]
            with _asking("delete files"):
                answer = self._client.delete_objects(Bucket=self._name, Delete={"Objects": files, "Quiet": True})
            if problems := answer.get("Errors"):
                raise StorageError(f"R2 did not delete {len(problems)} files: {problems[0].get('Message')}")

    # --- links for browsers. Making one sends nothing to R2. ---

    def upload_link(self, name: str, size: int) -> str:
        """Lets a browser save one JPEG of exactly this many bytes. R2 refuses any other."""
        file = {"Bucket": self._name, "Key": name, "ContentType": "image/jpeg", "ContentLength": size}
        return self._client.generate_presigned_url("put_object", Params=file, ExpiresIn=UPLOAD_LINK)

    def link(self, name: str) -> str:
        """Lets a browser see a file. It stops working after 10 to 15 minutes."""
        return self._view_link(name, int(time.time()) // SAME_LINK)

    def _new_view_link(self, name: str, period: int) -> str:
        file = {"Bucket": self._name, "Key": name, "ResponseCacheControl": f"private, max-age={VIEW_LINK}"}
        return self._client.generate_presigned_url("get_object", Params=file, ExpiresIn=VIEW_LINK)


@contextmanager
def _asking(what: str):
    try:
        yield
    except (BotoCoreError, ClientError) as error:
        raise StorageError(f"R2 did not {what}: {error}") from error
