.PHONY: help install test upload upload-gd download presign list usage

# Auto-load .env file
-include .env
export R2_ENDPOINT R2_ACCESS_KEY R2_SECRET_KEY R2_BUCKET

EXTRA_ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
UPLOAD_FILE := $(if $(FILE),$(FILE),$(firstword $(EXTRA_ARGS)))
GD_URL := $(if $(URL),$(URL),$(firstword $(EXTRA_ARGS)))
DOWNLOAD_TARGET := $(if $(KEY),$(KEY),$(if $(URL),$(URL),$(firstword $(EXTRA_ARGS))))
DOWNLOAD_DEST := $(if $(FILE),$(FILE),$(if $(OUTPUT),$(OUTPUT),$(word 2,$(EXTRA_ARGS))))
PRESIGN_KEY := $(if $(KEY),$(KEY),$(firstword $(EXTRA_ARGS)))
PRESIGN_EXPIRES := $(if $(EXPIRES),$(EXPIRES),86400)
LIST_PREFIX := $(if $(PREFIX),$(PREFIX),$(firstword $(EXTRA_ARGS)))

ifneq ($(filter upload upload-gd download presign list,$(firstword $(MAKECMDGOALS))),)
%:
	@:
endif

help:
	@echo "R2 Uploader & Downloader - Makefile Commands"
	@echo "============================================"
	@echo "make install                  - Install dependencies"
	@echo "make test                     - Run test suite"
	@echo "make upload <file>            - Upload local file to R2"
	@echo "make upload-gd <url>          - Download from Google Drive and upload to R2"
	@echo "make download <key|url>       - Download from R2 by key OR from presigned/public URL"
	@echo "make presign <key>            - Generate a presigned download URL for an R2 object"
	@echo "make list [prefix]            - List objects in the configured R2 bucket"
	@echo "make usage                    - Show total R2 bucket usage and storage size"
	@echo ""
	@echo "Examples:"
	@echo "  make upload ./file.mp4"
	@echo "  make upload ./file.mp4 PRESIGN=1"
	@echo "  make upload-gd 'https://drive.google.com/file/d/xxx/view'"
	@echo "  make download avatar.zip"
	@echo "  make download avatar.zip FILE=./my_avatar.zip"
	@echo "  make download 'https://my-bucket.72eb...r2.cloudflarestorage.com/avatar.zip?...'"
	@echo "  make presign avatar.zip"
	@echo "  make presign avatar.zip EXPIRES=3600"
	@echo "  make list"
	@echo "  make list PREFIX=avatars/"
	@echo "  make usage"
	@echo "  make test"
	@echo ""
	@echo "Credentials loaded from .env file"

install:
	pip install -r requirements.txt

test:
	python3 -m unittest discover tests/

upload:
	@file="$(UPLOAD_FILE)"; \
	if [ -z "$$file" ]; then \
		echo "Error: file required. Usage: make upload ./file.mp4"; \
		exit 1; \
	fi; \
	if [ ! -f "$$file" ]; then \
		echo "Error: File not found: $$file"; \
		exit 1; \
	fi; \
	presign_arg=""; \
	if [ "$$PRESIGN" = "1" ] || [ "$$PRESIGN" = "true" ]; then \
		presign_arg="--presign"; \
	fi; \
	echo "Uploading $$file..."; \
	python r2_upload.py "$$file" \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)" \
		$$presign_arg

upload-gd:
	@url="$(GD_URL)"; \
	echo "URL: $$url"; \
	if [ -z "$$url" ]; then \
		echo "Error: URL required. Usage: make upload-gd 'https://drive.google.com/...'"; \
		exit 1; \
	fi; \
	echo "Downloading from Google Drive..."; \
	if ! download_output=$$(python gd_download.py "$$url" 2>&1); then \
		printf '%s\n' "$$download_output"; \
		exit 1; \
	fi; \
	printf '%s\n' "$$download_output"; \
	filename=$$(printf '%s\n' "$$download_output" | sed -n 's/^OUTPUT_FILE=//p' | tail -1); \
	if [ -z "$$filename" ]; then \
		echo "Error: Download did not report an output file"; \
		exit 1; \
	fi; \
	if [ ! -f "$$filename" ]; then \
		echo "Error: Downloaded file not found: $$filename"; \
		exit 1; \
	fi; \
	filesize=$$(stat -c '%s' -- "$$filename"); \
	echo "Downloaded file: $$filename"; \
	echo "File size: $$filesize bytes ($$(numfmt --to=iec -- "$$filesize"))"; \
	presign_arg=""; \
	if [ "$$PRESIGN" = "1" ] || [ "$$PRESIGN" = "true" ]; then \
		presign_arg="--presign"; \
	fi; \
	echo "Uploading to R2..."; \
	if python r2_upload.py "$$filename" \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)" \
		$$presign_arg; then \
		echo "Removing local file $$filename..."; \
		rm -- "$$filename"; \
	else \
		exit 1; \
	fi

download:
	@target="$(DOWNLOAD_TARGET)"; \
	dest="$(DOWNLOAD_DEST)"; \
	if [ -z "$$target" ]; then \
		echo "Error: Target required. Usage: make download avatar.zip OR make download 'https://...'"; \
		exit 1; \
	fi; \
	output_arg=""; \
	if [ -n "$$dest" ]; then \
		output_arg="-o \"$$dest\""; \
	fi; \
	if echo "$$target" | grep -qE '^https?://'; then \
		eval "python r2_download.py \"$$target\" $$output_arg"; \
	else \
		eval "python r2_download.py \"$$target\" \
			--endpoint \"$(R2_ENDPOINT)\" \
			--access-key \"$(R2_ACCESS_KEY)\" \
			--secret-key \"$(R2_SECRET_KEY)\" \
			--bucket \"$(R2_BUCKET)\" \
			$$output_arg"; \
	fi

presign:
	@key="$(PRESIGN_KEY)"; \
	if [ -z "$$key" ]; then \
		echo "Error: Key required. Usage: make presign avatar.zip [EXPIRES=86400]"; \
		exit 1; \
	fi; \
	python r2_download.py "$$key" \
		--presign \
		--expires "$(PRESIGN_EXPIRES)" \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)"

list:
	@prefix="$(LIST_PREFIX)"; \
	prefix_arg=""; \
	if [ -n "$$prefix" ]; then \
		prefix_arg="--prefix \"$$prefix\""; \
	fi; \
	python r2_download.py --list \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)" \
		$$prefix_arg

usage:
	@python r2_usage.py \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)"
