#!/usr/bin/env python3
"""Display total storage used by objects in a Cloudflare R2 bucket."""

import argparse
import sys

from botocore.config import Config
import boto3
from botocore.exceptions import ClientError


def format_bytes(size: int) -> str:
    """Format a byte count using binary units."""
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if value < 1024 or unit == "PiB":
            return f"{value:.2f} {unit}" if unit != "B" else f"{size:,} B"
        value /= 1024
    return f"{size:,} B"


def total_bucket_size(client, bucket: str) -> tuple[int, int]:
    """Return (object count, total bytes) for a bucket."""
    object_count = 0
    total_bytes = 0
    paginator = client.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket):
        for item in page.get("Contents", []):
            object_count += 1
            total_bytes += item.get("Size", 0)

    return object_count, total_bytes


def main() -> int:
    parser = argparse.ArgumentParser(description="Show Cloudflare R2 bucket usage")
    parser.add_argument("--bucket", required=True, help="R2 bucket name")
    parser.add_argument("--endpoint", required=True, help="R2 endpoint URL")
    parser.add_argument("--access-key", required=True, help="R2 access key ID")
    parser.add_argument("--secret-key", required=True, help="R2 secret access key")
    args = parser.parse_args()

    client = boto3.client(
        "s3",
        endpoint_url=args.endpoint,
        aws_access_key_id=args.access_key,
        aws_secret_access_key=args.secret_key,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
    )

    try:
        object_count, total_bytes = total_bucket_size(client, args.bucket)
    except ClientError as error:
        print(f"Error: Could not read R2 bucket usage: {error}", file=sys.stderr)
        return 1

    print(f"R2 bucket: {args.bucket}")
    print(f"Objects: {object_count:,}")
    print(f"Total used: {total_bytes:,} bytes ({format_bytes(total_bytes)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
