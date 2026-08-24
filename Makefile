.PHONY: help install upload upload-gd usage

# Auto-load .env file
-include .env
export R2_ENDPOINT R2_ACCESS_KEY R2_SECRET_KEY R2_BUCKET

EXTRA_ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
UPLOAD_FILE := $(if $(FILE),$(FILE),$(firstword $(EXTRA_ARGS)))
GD_URL := $(if $(URL),$(URL),$(firstword $(EXTRA_ARGS)))

ifneq ($(filter upload upload-gd,$(firstword $(MAKECMDGOALS))),)
%:
	@:
endif

help:
	@echo "R2 Uploader - Makefile Commands"
	@echo "================================"
	@echo "make install              - Install dependencies"
	@echo "make upload               - Upload local file"
	@echo "make upload-gd            - Download from Google Drive and upload to R2"
	@echo "make usage               - Show total R2 bucket usage"
	@echo ""
	@echo "Examples:"
	@echo "  make upload ./file.mp4"
	@echo "  make upload FILE=./file.mp4"
	@echo "  make upload-gd 'https://drive.google.com/file/d/xxx/view'"
	@echo "  make upload-gd URL='https://drive.google.com/file/d/xxx/view'"
	@echo ""
	@echo "Credentials loaded from .env file"

install:
	pip install -r requirements.txt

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
	echo "Uploading $$file..."; \
	python r2_upload.py "$$file" \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)"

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
	echo "Uploading to R2..."; \
	if python r2_upload.py "$$filename" \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)"; then \
		echo "Removing local file $$filename..."; \
		rm -- "$$filename"; \
	else \
		exit 1; \
	fi

usage:
	@python r2_usage.py \
		--endpoint "$(R2_ENDPOINT)" \
		--access-key "$(R2_ACCESS_KEY)" \
		--secret-key "$(R2_SECRET_KEY)" \
		--bucket "$(R2_BUCKET)"
