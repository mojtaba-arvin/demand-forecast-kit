# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
ARG PYTHON_BASE
FROM ${PYTHON_BASE}

ARG SOURCE_SHA
ARG PYTHON_BASE
LABEL org.opencontainers.image.title="Demand Forecast Kit external benchmark runner" \
      org.opencontainers.image.source="https://github.com/mojtaba-arvin/demand-forecast-kit" \
      org.opencontainers.image.revision="${SOURCE_SHA}" \
      org.opencontainers.image.base.name="${PYTHON_BASE}"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/opt/dfk

RUN test -n "${SOURCE_SHA}" \
    && printf '%s' "${SOURCE_SHA}" | grep -Eq '^[0-9a-f]{40}$' \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin runner \
    && install -d -o runner -g runner /opt/dfk /work/evidence

WORKDIR /opt/dfk
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY bench/ bench/
RUN python -m pip install --no-cache-dir --disable-pip-version-check ".[api,benchmark]" \
    && python -c "import polars, fastapi, statsforecast, fastexcel; import demand_forecast_kit"

RUN printf '%s\n' "${SOURCE_SHA}" > /opt/dfk/SOURCE_REVISION \
    && chmod 0444 /opt/dfk/SOURCE_REVISION \
    && chown -R runner:runner /opt/dfk /work

USER runner
WORKDIR /work
ENTRYPOINT ["python", "/opt/dfk/bench/external_acceptance.py"]
