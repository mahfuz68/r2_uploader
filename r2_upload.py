#!/usr/bin/env python3
"""
Cloudflare R2 Large File Uploader
Uploads large files using multipart upload for reliability and speed.
"""

import argparse
import os
import sys
import threading
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


class ProgressPercentage:
    """Callback class for tracking upload progress."""

    def __init__(self, filename: str):
        self._filename = filename
        self._size = os.path.getsize(filename)
        self._bytes_uploaded = 0
        self._lock = threading.Lock()

    def __call__(self, bytes_amount: int):
        with self._lock:
            self._bytes_uploaded += bytes_amount
            percentage = (self._bytes_uploaded / self._size) * 100
            print(f"\r{self._filename}: {self._bytes_uploaded:,} / {self._size:,} bytes ({percentage:.1f}%)", end="")


def create_r2_client(
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    region: str = "auto",
) -> boto3.client:
    """Create an S3 client configured for Cloudflare R2."""

    config = Config(
        signature_version="s3v4",
        retries={"max_attempts": 3},
    )

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
        config=config,
    )


def upload_file(
    client: boto3.client,
    bucket: str,
    file_path: str,
    key: str | None = None,
    multipart_threshold: int = 100 * 1024 * 1024,  # 100MB default
    multipart_chunksize: int = 50 * 1024 * 1024,   # 50MB chunks
) -> bool:
    """
    Upload a file to R2 with progress tracking.

    Args:
        client: S3 client
        bucket: R2 bucket name
        file_path: Local file path
        key: S3 object key (defaults to filename)
        multipart_threshold: Files larger than this use multipart upload
        multipart_chunksize: Chunk size for multipart uploads

    Returns:
        True if successful
    """
    from boto3.s3.transfer import TransferConfig

    path = Path(file_path)
    if not path.exists():
        print(f"Error: File not found: {file_path}")
        return False

    if key is None:
        key = path.name

    # Configure multipart upload
    config = TransferConfig(
        multipart_threshold=multipart_threshold,
        multipart_chunksize=multipart_chunksize,
    )

    print(f"Uploading {file_path} ({path.stat().st_size:,} bytes) to r2://{bucket}/{key}")

    try:
        client.upload_file(
            file_path,
            bucket,
            key,
            Config=config,
            Callback=ProgressPercentage(file_path),
        )
        print(f"\n✓ Successfully uploaded to r2://{bucket}/{key}")
        return True

    except ClientError as e:
        print(f"\n✗ Upload failed: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Upload large files to Cloudflare R2")
    parser.add_argument("file", help="File to upload")
    parser.add_argument("--bucket", required=True, help="R2 bucket name")
    parser.add_argument("--key", help="S3 object key (default: filename)")
    parser.add_argument("--endpoint", required=True, help="R2 endpoint URL")
    parser.add_argument("--access-key", required=True, help="R2 access key ID")
    parser.add_argument("--secret-key", required=True, help="R2 secret access key")
    parser.add_argument(
        "--threshold",
        type=int,
        default=100,
        help="Multipart threshold in MB (default: 100)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=50,
        help="Chunk size in MB for multipart uploads (default: 50)",
    )

    args = parser.parse_args()

    # Convert MB to bytes
    threshold_bytes = args.threshold * 1024 * 1024
    chunk_bytes = args.chunk_size * 1024 * 1024

    # Create R2 client
    client = create_r2_client(
        endpoint_url=args.endpoint,
        access_key=args.access_key,
        secret_key=args.secret_key,
    )

    # Upload
    success = upload_file(
        client=client,
        bucket=args.bucket,
        file_path=args.file,
        key=args.key,
        multipart_threshold=threshold_bytes,
        multipart_chunksize=chunk_bytes,
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()