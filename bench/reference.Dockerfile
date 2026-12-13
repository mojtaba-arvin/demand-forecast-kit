# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
# Pin the exact base image used by the 2026-12-12 AMD EPYC 7763 reference cohort.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

WORKDIR /workspace

COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY bench/ bench/

# The constraints file freezes the complete recorded dependency cohort, including
# transitive dependencies such as filelock whose upstream versions can drift.
RUN python -m pip install --no-cache-dir --disable-pip-version-check \
    --constraint bench/reference-constraints.txt \
    ".[dev,api,api-test,benchmark]"

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
