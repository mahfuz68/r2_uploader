# R2 Uploader

Upload large files to Cloudflare R2 from local files or Google Drive links.

## Features

- Multipart upload for large files (automatic)
- Progress tracking
- Google Drive download and upload
- Credentials loaded from `.env` file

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

## Usage

### Upload Local File

```bash
make upload ./file.mp4
```

Or with explicit FILE variable:

```bash
make upload FILE=./file.mp4
```

### Upload from Google Drive

```bash
make upload-gd 'https://drive.google.com/file/d/FILE_ID/view'
```

Or with URL variable:

```bash
make upload-gd URL='https://drive.google.com/file/d/FILE_ID/view'
```

After downloading, `make upload-gd` displays the local filename and file size. After a successful R2 upload, it removes the downloaded local file. If the upload fails, the local file is kept so it can be retried.

### Show R2 Usage

Display the total number of objects and total storage used by the configured bucket:

```bash
make usage
```

## Commands

| Command | Description |
|---------|-------------|
| `make install` | Install Python dependencies |
| `make upload ./file` | Upload local file to R2 |
| `make upload-gd 'URL'` | Download from Google Drive and upload to R2 |
| `make usage` | Show total objects and storage used in R2 |
| `make help` | Show available commands |

## Requirements

- Python 3.10+
- boto3
- gdown

## License

MIT
