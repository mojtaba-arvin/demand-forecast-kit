# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
FROM python:3.13-slim

WORKDIR /workspace

COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY bench/ bench/

RUN python -m pip install --no-cache-dir --disable-pip-version-check ".[dev,api,api-test,benchmark]"

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
