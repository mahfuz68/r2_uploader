# R2 Uploader & Downloader

Upload and download large files to and from Cloudflare R2, support Google Drive links, and generate presigned download URLs.

## Features

- **R2 Download**:
  - Download directly from R2 bucket by object key with real-time progress, speed (MB/s), and ETA
  - Download directly from presigned R2 URLs or public HTTP(S) links
  - Atomic downloads using `.tmp` buffers to prevent corrupted files on interruption
- **Presigned URLs**:
  - Generate presigned download GET URLs for any R2 object with custom expiration (e.g. 24 hours)
  - Optional auto-generation of presigned download links right after file upload (`PRESIGN=1`)
- **R2 Upload**:
  - Automatic multipart upload for large files
  - Live progress tracking
  - Upload directly from Google Drive sharing links
- **Bucket Management**:
  - List objects with file sizes and timestamps
  - Inspect total storage and object counts (`make usage`)
- **Credential Loading**:
  - Credentials automatically loaded from `.env` file

---

## Setup

```bash
# Install dependencies
make install
```

### Configure Credentials

Copy `.env.example` to `.env` and fill in your Cloudflare R2 credentials:

```bash
cp .env.example .env
```

Edit `.env` with your values from Cloudflare Dashboard:
- **R2_ENDPOINT**: `https://<account-id>.r2.cloudflarestorage.com`
- **R2_ACCESS_KEY**: Your R2 access key ID
- **R2_SECRET_KEY**: Your R2 secret access key
- **R2_BUCKET**: Your bucket name

---

## Usage

### 1. Download from R2

#### Download by Object Key

Download an object from your configured R2 bucket:

```bash
make download avatar.zip
```

Save to a custom destination filename or path:

```bash
make download avatar.zip FILE=./my_avatar.zip
```

#### Download from Presigned / HTTP URL

Download directly from a Cloudflare R2 presigned URL (such as a shared GetObject link):

```bash
make download 'https://my-bucket.72eb203e2db50477ccfcc37f8680a8d5.r2.cloudflarestorage.com/avatar.zip?X-Amz-Algorithm=AWS4-HMAC-SHA256&...'
```

Or specify output path:

```bash
make download 'https://.../avatar.zip?...' FILE=./avatar_saved.zip
```

---

### 2. Generate Presigned Download URLs

Generate a presigned GET URL that allows anyone (or any client/script) to download an object without R2 credentials:

```bash
make presign avatar.zip
```

Set a custom expiration time (in seconds, default: 86400 = 24 hours):

```bash
make presign avatar.zip EXPIRES=3600
```

---

### 3. Upload Local File

Upload a local file to R2:

```bash
make upload ./file.mp4
```

Upload and automatically output a presigned download URL upon completion:

```bash
make upload ./file.mp4 PRESIGN=1
```

---

### 4. Upload from Google Drive

Download from Google Drive and upload to Cloudflare R2:

```bash
make upload-gd 'https://drive.google.com/file/d/FILE_ID/view'
```

With presigned URL generation:

```bash
make upload-gd 'https://drive.google.com/file/d/FILE_ID/view' PRESIGN=1
```

After downloading, `make upload-gd` displays the local filename and file size. After a successful R2 upload, it removes the downloaded local file. If the upload fails, the local file is kept so it can be retried.

---

### 5. List Bucket Objects

List objects in the configured bucket with their sizes and last modified dates:

```bash
make list
```

Filter objects by prefix:

```bash
make list PREFIX=avatars/
```

---

### 6. Show R2 Usage

Display the total number of objects and total storage used by the bucket:

```bash
make usage
```

---

## Direct Python CLI Usage

You can also run the scripts directly:

```bash
# Download by key
python r2_download.py avatar.zip

# Download from URL
python r2_download.py 'https://.../avatar.zip?...'

# Generate presigned URL
python r2_download.py avatar.zip --presign --expires 86400

# List objects
python r2_download.py --list

# Upload file
python r2_upload.py ./file.mp4 --presign
```

---

## Commands

| Command | Description |
|---------|-------------|
| `make install` | Install Python dependencies |
| `make test` | Run test suite |
| `make download <key\|url>` | Download from R2 by key or presigned/HTTP URL |
| `make presign <key>` | Generate presigned download URL for R2 object |
| `make list [prefix]` | List objects in the configured R2 bucket |
| `make upload <file>` | Upload local file to R2 (`PRESIGN=1` optional) |
| `make upload-gd <url>` | Download from Google Drive and upload to R2 |
| `make usage` | Show total objects and storage used in R2 |
| `make help` | Show available commands |

---

## Requirements

- Python 3.10+
- boto3
- gdown

## License

MIT
