#!/usr/bin/env python3
"""Display total storage used by objects in a Cloudflare R2 bucket."""

import argparse
import os
import sys
from pathlib import Path

from botocore.config import Config
import boto3
from botocore.exceptions import ClientError


def load_dotenv(filepath: str | Path = ".env") -> None:
    """Load key-value pairs from .env file into os.environ if not already set."""
    env_path = Path(filepath)
    if not env_path.is_file():
        parent_env = env_path.resolve().parent / ".env"
        if parent_env.is_file():
            env_path = parent_env
        else:
            return

    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip("'\"")
                if key and key not in os.environ:
                    os.environ[key] = val
    except Exception:
        pass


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
    load_dotenv()

    parser = argparse.ArgumentParser(description="Show Cloudflare R2 bucket usage")
    parser.add_argument(
        "--bucket",
        default=os.environ.get("R2_BUCKET"),
        help="R2 bucket name (default: $R2_BUCKET from .env)",
    )
    parser.add_argument(
        "--endpoint",
        default=os.environ.get("R2_ENDPOINT"),
        help="R2 endpoint URL (default: $R2_ENDPOINT from .env)",
    )
    parser.add_argument(
        "--access-key",
        default=os.environ.get("R2_ACCESS_KEY"),
        help="R2 access key ID (default: $R2_ACCESS_KEY from .env)",
    )
    parser.add_argument(
        "--secret-key",
        default=os.environ.get("R2_SECRET_KEY"),
        help="R2 secret access key (default: $R2_SECRET_KEY from .env)",
    )
    args = parser.parse_args()

    if not args.endpoint or not args.access_key or not args.secret_key or not args.bucket:
        print("Error: --bucket, --endpoint, --access-key, and --secret-key are required.")
        print("Configure them in .env or pass as command-line arguments.")
        return 1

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
