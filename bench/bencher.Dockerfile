# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
FROM python:3.13-slim

WORKDIR /workspace

COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY bench/ bench/

RUN python -m pip install --no-cache-dir --disable-pip-version-check ".[api,api-test]"

ENV PYTHONUNBUFFERED=1
