#!/usr/bin/env python3
"""
Cloudflare R2 Downloader
Download files from Cloudflare R2 bucket or from R2 presigned/public URLs.
Also supports generating presigned download URLs and listing bucket objects.
"""

import argparse
import datetime
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def load_dotenv(filepath: str | Path = ".env") -> None:
    """Load key-value pairs from .env file into os.environ if not already set."""
    env_path = Path(filepath)
    if not env_path.is_file():
        # Also check parent directory if run from subfolder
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


def format_bytes(size: float | int) -> str:
    """Format byte count into a human-readable string."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if value < 1024 or unit == "PB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def is_url(target: str) -> bool:
    """Check if the target string is an HTTP or HTTPS URL."""
    parsed = urllib.parse.urlparse(target)
    return parsed.scheme in ("http", "https")


def extract_filename_from_url(url: str, default: str = "downloaded_file") -> str:
    """Extract clean filename from a URL path, stripping query parameters."""
    parsed = urllib.parse.urlparse(url)
    filename = Path(parsed.path).name
    # URL decode filename in case of percent-encoded characters
    filename = urllib.parse.unquote(filename).strip()
    return filename if filename else default


class DownloadProgress:
    """Track and display download progress with speed and ETA."""

    def __init__(self, filename: str, total_size: int | None = None):
        self.filename = filename
        self.total_size = total_size
        self.downloaded = 0
        self.start_time = time.time()
        self.last_update_time = self.start_time
        self._lock = threading.Lock()

    def __call__(self, chunk_bytes: int):
        """Callable interface compatible with boto3 transfer callback."""
        self.update(chunk_bytes)

    def update(self, chunk_bytes: int):
        with self._lock:
            self.downloaded += chunk_bytes
            now = time.time()
            # Throttle console updates to at most ~15 fps unless finished
            if (
                now - self.last_update_time < 0.07
                and self.total_size
                and self.downloaded < self.total_size
            ):
                return
            self.last_update_time = now
            elapsed = now - self.start_time
            speed = self.downloaded / elapsed if elapsed > 0 else 0
            speed_str = f"{format_bytes(speed)}/s"

            if self.total_size and self.total_size > 0:
                percent = (self.downloaded / self.total_size) * 100
                remaining = max(0, self.total_size - self.downloaded)
                eta_secs = int(remaining / speed) if speed > 0 else 0
                eta_str = f"ETA: {eta_secs // 60:02d}:{eta_secs % 60:02d}"
                print(
                    f"\r{self.filename}: {format_bytes(self.downloaded)} / {format_bytes(self.total_size)} "
                    f"({percent:5.1f}%) - {speed_str} - {eta_str}   ",
                    end="",
                    flush=True,
                )
            else:
                print(
                    f"\r{self.filename}: {format_bytes(self.downloaded)} downloaded - {speed_str}   ",
                    end="",
                    flush=True,
                )

    def done(self):
        print()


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


def download_from_url(
    url: str,
    output_path: str | None = None,
    chunk_size: int = 1024 * 64,
) -> bool:
    """
    Download a file from an HTTP/HTTPS URL (including R2 presigned URLs).

    Args:
        url: Direct or presigned URL to download
        output_path: Destination local file path (optional, inferred from URL if omitted)
        chunk_size: Stream buffer size in bytes

    Returns:
        True if download succeeded, False otherwise
    """
    if not output_path:
        output_path = extract_filename_from_url(url)

    dest_path = Path(output_path).resolve()
    temp_path = dest_path.with_name(f"{dest_path.name}.tmp")

    print("Connecting to URL...")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "R2-Downloader/1.0 (Cloudflare R2 Client)"},
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            content_length = response.headers.get("Content-Length")
            total_size = int(content_length) if content_length and content_length.isdigit() else None

            # Check if server provided a filename in Content-Disposition
            content_disposition = response.headers.get("Content-Disposition", "")
            if not output_path or output_path == "downloaded_file":
                if "filename=" in content_disposition:
                    cd_name = content_disposition.split("filename=")[-1].strip('"\'; ')
                    if cd_name:
                        dest_path = Path(cd_name).resolve()
                        temp_path = dest_path.with_name(f"{dest_path.name}.tmp")

            size_str = format_bytes(total_size) if total_size else "unknown size"
            print(f"Downloading to {dest_path.name} ({size_str})...")

            dest_path.parent.mkdir(parents=True, exist_ok=True)
            progress = DownloadProgress(dest_path.name, total_size)
            start_time = time.time()

            with open(temp_path, "wb") as f:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    progress.update(len(chunk))

            progress.done()
            # Atomically replace destination file on successful download
            temp_path.replace(dest_path)

            elapsed = max(0.01, time.time() - start_time)
            final_size = dest_path.stat().st_size
            speed_str = format_bytes(final_size / elapsed)
            print(
                f"✓ Successfully downloaded {dest_path.name} ({format_bytes(final_size)} in {elapsed:.1f}s, {speed_str}/s)"
            )
            print(f"  Location: {dest_path}")
            return True

    except urllib.error.HTTPError as e:
        print(f"\n✗ Download failed: HTTP {e.code} {e.reason}")
        if e.code == 403:
            print("  Note: For R2 presigned URLs, HTTP 403 indicates the signature expired, URL is malformed, or credentials lack permission.")
        elif e.code == 404:
            print("  Note: The requested file was not found on the server.")
        try:
            e.close()
        except Exception:
            pass
        return False
    except urllib.error.URLError as e:
        print(f"\n✗ Network error connecting to URL: {e.reason}")
        return False
    except Exception as e:
        print(f"\n✗ Error during download: {e}")
        return False
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def download_from_r2(
    client: boto3.client,
    bucket: str,
    key: str,
    output_path: str | None = None,
) -> bool:
    """
    Download an object directly from an R2 bucket using S3 API.

    Args:
        client: Configured boto3 S3 client
        bucket: R2 bucket name
        key: S3 object key in the bucket
        output_path: Local destination path (defaults to key filename)

    Returns:
        True if successful, False otherwise
    """
    # Clean key if passed as r2://bucket/key
    if key.startswith("r2://"):
        parts = key[5:].split("/", 1)
        if len(parts) == 2:
            bucket = parts[0]
            key = parts[1]
        elif len(parts) == 1:
            key = parts[0]

    if not output_path:
        output_path = Path(key).name
        if not output_path:
            output_path = "downloaded_file"

    dest_path = Path(output_path).resolve()
    temp_path = dest_path.with_name(f"{dest_path.name}.tmp")

    print(f"Checking object r2://{bucket}/{key}...")
    try:
        head = client.head_object(Bucket=bucket, Key=key)
        total_size = head.get("ContentLength", 0)
    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "")
        if error_code in ("404", "NoSuchKey", "NotFound"):
            print(f"✗ Error: Object '{key}' does not exist in bucket '{bucket}'")
        elif error_code in ("403", "AccessDenied"):
            print(f"✗ Error: Access denied to object '{key}' in bucket '{bucket}' (check credentials)")
        else:
            print(f"✗ Error accessing r2://{bucket}/{key}: {e}")
        return False

    print(f"Downloading r2://{bucket}/{key} ({format_bytes(total_size)}) to {dest_path.name}...")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    progress = DownloadProgress(dest_path.name, total_size)
    start_time = time.time()

    try:
        client.download_file(
            Bucket=bucket,
            Key=key,
            Filename=str(temp_path),
            Callback=progress,
        )
        progress.done()
        temp_path.replace(dest_path)

        elapsed = max(0.01, time.time() - start_time)
        final_size = dest_path.stat().st_size
        speed_str = format_bytes(final_size / elapsed)
        print(
            f"✓ Successfully downloaded r2://{bucket}/{key} ({format_bytes(final_size)} in {elapsed:.1f}s, {speed_str}/s)"
        )
        print(f"  Location: {dest_path}")
        return True

    except ClientError as e:
        print(f"\n✗ Download failed: {e}")
        return False
    except Exception as e:
        print(f"\n✗ Error: {e}")
        return False
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def generate_presigned_download_url(
    client: boto3.client,
    bucket: str,
    key: str,
    expires_in: int = 86400,
) -> str:
    """Generate a presigned GET URL for an object in Cloudflare R2."""
    if key.startswith("r2://"):
        parts = key[5:].split("/", 1)
        if len(parts) == 2:
            bucket = parts[0]
            key = parts[1]

    url = client.generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires_in,
    )
    return url


def list_bucket_objects(
    client: boto3.client,
    bucket: str,
    prefix: str = "",
    limit: int = 100,
) -> bool:
    """List objects in the R2 bucket with sizes and timestamps."""
    print(f"Listing objects in r2://{bucket}/{prefix}* (up to {limit}):\n")
    try:
        paginator = client.get_paginator("list_objects_v2")
        count = 0
        total_bytes = 0

        header = f"{'Object Key':<45} {'Size':>12}  {'Last Modified':<20}"
        print(header)
        print("-" * len(header))

        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for item in page.get("Contents", []):
                count += 1
                key = item["Key"]
                size = item["Size"]
                total_bytes += size
                last_modified = item["LastModified"].strftime("%Y-%m-%d %H:%M:%S UTC")
                print(f"{key:<45} {format_bytes(size):>12}  {last_modified:<20}")
                if count >= limit:
                    break
            if count >= limit:
                break

        if count == 0:
            print("  (Bucket is empty or no objects matched prefix)")
        else:
            print("-" * len(header))
            print(f"Total: {count} object(s), {format_bytes(total_bytes)} ({total_bytes:,} bytes)")
        return True

    except ClientError as e:
        print(f"✗ Failed to list bucket objects: {e}")
        return False


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Download files from Cloudflare R2 or generate presigned download URLs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Download from R2 bucket by object key
  python r2_download.py avatar.zip

  # Download from R2 presigned / HTTP URL
  python r2_download.py 'https://my-bucket.72eb203e...r2.cloudflarestorage.com/avatar.zip?...'

  # Download to custom output path
  python r2_download.py avatar.zip -o ./downloads/my_avatar.zip

  # Generate presigned download URL (valid for 24 hours)
  python r2_download.py avatar.zip --presign

  # Generate presigned URL with custom expiration (1 hour)
  python r2_download.py avatar.zip --presign --expires 3600

  # List objects in bucket
  python r2_download.py --list
        """,
    )

    parser.add_argument(
        "target",
        nargs="?",
        help="Object key in R2, or HTTP/presigned URL to download, or key to presign",
    )
    parser.add_argument("-o", "--output", help="Destination file path for downloaded file")
    parser.add_argument(
        "--bucket",
        default=os.environ.get("R2_BUCKET"),
        help="R2 bucket name (default: $R2_BUCKET from environment/.env)",
    )
    parser.add_argument(
        "--endpoint",
        default=os.environ.get("R2_ENDPOINT"),
        help="R2 endpoint URL (default: $R2_ENDPOINT from environment/.env)",
    )
    parser.add_argument(
        "--access-key",
        default=os.environ.get("R2_ACCESS_KEY"),
        help="R2 access key ID (default: $R2_ACCESS_KEY from environment/.env)",
    )
    parser.add_argument(
        "--secret-key",
        default=os.environ.get("R2_SECRET_KEY"),
        help="R2 secret access key (default: $R2_SECRET_KEY from environment/.env)",
    )
    parser.add_argument(
        "--presign",
        action="store_true",
        help="Generate a presigned download URL instead of downloading",
    )
    parser.add_argument(
        "--expires",
        type=int,
        default=86400,
        help="Expiration time in seconds for presigned URL (default: 86400 = 24 hours)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List objects in the configured R2 bucket",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="Prefix filter for --list",
    )
    parser.add_argument(
        "--addressing-style",
        default="virtual",
        choices=["virtual", "path", "auto"],
        help="S3 addressing style (default: virtual)",
    )

    args = parser.parse_args()

    # Case 1: List objects in bucket
    if args.list:
        if not args.endpoint or not args.access_key or not args.secret_key or not args.bucket:
            print("Error: --endpoint, --access-key, --secret-key, and --bucket are required for listing.")
            print("Set them in .env or pass as command-line arguments.")
            sys.exit(1)
        client = create_r2_client(
            endpoint_url=args.endpoint,
            access_key=args.access_key,
            secret_key=args.secret_key,
            addressing_style=args.addressing_style,
        )
        success = list_bucket_objects(client, args.bucket, prefix=args.prefix)
        sys.exit(0 if success else 1)

    if not args.target:
        parser.print_help()
        sys.exit(1)

    # Case 2: Target is an HTTP/HTTPS URL (e.g. presigned R2 URL)
    if is_url(args.target):
        if args.presign:
            print("Error: Cannot presign a URL. Pass an object key to generate a presigned URL.")
            sys.exit(1)
        success = download_from_url(args.target, output_path=args.output)
        sys.exit(0 if success else 1)

    # Case 3: Target is an R2 key
    if not args.endpoint or not args.access_key or not args.secret_key or not args.bucket:
        print("Error: R2 credentials are required. Specify --bucket, --endpoint, --access-key, and --secret-key,")
        print("or define them in .env (R2_BUCKET, R2_ENDPOINT, R2_ACCESS_KEY, R2_SECRET_KEY).")
        sys.exit(1)

    client = create_r2_client(
        endpoint_url=args.endpoint,
        access_key=args.access_key,
        secret_key=args.secret_key,
        addressing_style=args.addressing_style,
    )

    # Case 3a: Generate presigned URL
    if args.presign:
        try:
            url = generate_presigned_download_url(
                client=client,
                bucket=args.bucket,
                key=args.target,
                expires_in=args.expires,
            )
            expire_dt = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=args.expires)
            hours = args.expires / 3600
            print("=" * 60)
            print("Cloudflare R2 Presigned Download URL")
            print("=" * 60)
            print(f"Bucket:     {args.bucket}")
            print(f"Object Key: {args.target}")
            print(f"Expires In: {args.expires} seconds ({hours:.1f} hours)")
            print(f"Expires At: {expire_dt.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            print("\nDownload URL:")
            print(url)
            print("\nQuick Download Commands:")
            print(f"  curl -O \"{url}\"")
            print(f"  make download \"{url}\"")
            print("=" * 60)
            sys.exit(0)
        except ClientError as e:
            print(f"✗ Error generating presigned URL: {e}")
            sys.exit(1)

    # Case 3b: Download object from R2 bucket
    success = download_from_r2(
        client=client,
        bucket=args.bucket,
        key=args.target,
        output_path=args.output,
    )
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
