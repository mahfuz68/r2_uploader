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
            percentage = (self._bytes_uploaded / self._size) * 100 if self._size > 0 else 100
            print(f"\r{self._filename}: {self._bytes_uploaded:,} / {self._size:,} bytes ({percentage:.1f}%)", end="")


def create_r2_client(
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    region: str = "auto",
    addressing_style: str = "virtual",
) -> boto3.client:
    """Create an S3 client configured for Cloudflare R2."""

    config_kwargs = {
        "signature_version": "s3v4",
        "retries": {"max_attempts": 3},
    }
    if addressing_style:
        config_kwargs["s3"] = {"addressing_style": addressing_style}

    config = Config(**config_kwargs)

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
    presign: bool = False,
    presign_expires: int = 86400,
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
        presign: Whether to generate a presigned download URL after upload
        presign_expires: Expiration in seconds for presigned URL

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

        if presign:
            url = client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=presign_expires,
            )
            hours = presign_expires / 3600
            print(f"\nPresigned Download URL (expires in {presign_expires}s / {hours:.1f}h):")
            print(f"{url}")

        return True

    except ClientError as e:
        print(f"\n✗ Upload failed: {e}")
        return False


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Upload large files to Cloudflare R2")
    parser.add_argument("file", help="File to upload")
    parser.add_argument(
        "--bucket",
        default=os.environ.get("R2_BUCKET"),
        help="R2 bucket name (default: $R2_BUCKET from .env)",
    )
    parser.add_argument("--key", help="S3 object key (default: filename)")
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
    parser.add_argument(
        "--presign",
        action="store_true",
        help="Generate a presigned download URL after successful upload",
    )
    parser.add_argument(
        "--presign-expires",
        type=int,
        default=86400,
        help="Expiration in seconds for presigned download URL (default: 86400 = 24 hours)",
    )

    args = parser.parse_args()

    if not args.endpoint or not args.access_key or not args.secret_key or not args.bucket:
        print("Error: --bucket, --endpoint, --access-key, and --secret-key are required.")
        print("Configure them in .env or pass as command-line arguments.")
        sys.exit(1)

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
        presign=args.presign,
        presign_expires=args.presign_expires,
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
