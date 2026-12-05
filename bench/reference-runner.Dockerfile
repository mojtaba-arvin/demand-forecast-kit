# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
ARG PYTHON_BASE=python:3.13-slim
FROM ${PYTHON_BASE}

ARG SOURCE_SHA
ARG PYTHON_BASE
ARG BUILD_RUN_ID
LABEL org.opencontainers.image.title="Demand Forecast Kit external benchmark runner" \
      org.opencontainers.image.source="https://github.com/mojtaba-arvin/demand-forecast-kit" \
      org.opencontainers.image.revision="${SOURCE_SHA}" \
      org.opencontainers.image.base.name="${PYTHON_BASE}" \
      com.github.actions.run-id="${BUILD_RUN_ID}"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/opt/dfk

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && test -n "${SOURCE_SHA}" \
    && printf '%s' "${SOURCE_SHA}" | grep -Eq '^[0-9a-f]{40}$' \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin runner \
    && install -d -o runner -g runner /opt/dfk /work/evidence

WORKDIR /opt/dfk
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY bench/__init__.py bench/run_benchmarks.py bench/calibrate_baseline.py bench/compare_baselines.py bench/external_acceptance.py bench/
RUN python -m pip install --no-cache-dir --disable-pip-version-check ".[api,api-test]" \
    && python -c "import polars, fastapi, httpx; import demand_forecast_kit"

RUN printf '%s\n' "${SOURCE_SHA}" > /opt/dfk/SOURCE_REVISION \
    && printf '{"source_sha":"%s","build_run_id":"%s","build_run_url":"https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/%s","base_image":"%s"}\n' "${SOURCE_SHA}" "${BUILD_RUN_ID}" "${BUILD_RUN_ID}" "${PYTHON_BASE}" > /opt/dfk/IMAGE_BUILD.json \
    && chmod 0444 /opt/dfk/SOURCE_REVISION /opt/dfk/IMAGE_BUILD.json \
    && chown -R runner:runner /opt/dfk /work

USER runner
RUN python -c "import bench.run_benchmarks, bench.calibrate_baseline; print('benchmark modules ready')"
WORKDIR /work
ENTRYPOINT ["python", "/opt/dfk/bench/external_acceptance.py"]
