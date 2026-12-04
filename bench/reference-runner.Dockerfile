# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl docker.io git gh jq libicu74 libkrb5-3 liblttng-ust1 \
    libssl3t64 libunwind8 python3 python3-venv tar uidmap unzip \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /bin/bash runner \
    && install -d -o runner -g runner /opt/actions-runner /opt/dfk/bench /opt/dfk/artifacts

COPY bench/ /opt/dfk/bench/
COPY bench/reference-runner-entrypoint.sh /usr/local/bin/reference-runner-entrypoint
RUN chmod 0755 /usr/local/bin/reference-runner-entrypoint

WORKDIR /opt/dfk
ENTRYPOINT ["/usr/local/bin/reference-runner-entrypoint"]
