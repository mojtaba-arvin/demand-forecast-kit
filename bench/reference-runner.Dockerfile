# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
FROM ubuntu:24.04

ARG ACTIONS_RUNNER_VERSION=2.338.2
ENV DEBIAN_FRONTEND=noninteractive \
    ACTIONS_RUNNER_VERSION=${ACTIONS_RUNNER_VERSION}

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl docker.io git gh jq libicu74 libkrb5-3 liblttng-ust1 \
    libssl3t64 libunwind8 python3 python3-venv tar uidmap unzip \
    && useradd --create-home --uid 10001 --shell /bin/bash runner \
    && install -d -o runner -g runner /opt/actions-runner /opt/dfk/bench /opt/dfk/artifacts \
    && curl --fail-with-body --location --silent --show-error \
      "https://github.com/actions/runner/releases/download/v${ACTIONS_RUNNER_VERSION}/actions-runner-linux-x64-${ACTIONS_RUNNER_VERSION}.tar.gz" \
      --output /tmp/actions-runner.tar.gz \
    && tar -xzf /tmp/actions-runner.tar.gz -C /opt/actions-runner \
    && rm -f /tmp/actions-runner.tar.gz \
    && /opt/actions-runner/bin/installdependencies.sh \
    && chown -R runner:runner /opt/actions-runner \
    && rm -rf /var/lib/apt/lists/*

COPY bench/ /opt/dfk/bench/
COPY bench/reference-runner-entrypoint.sh /usr/local/bin/reference-runner-entrypoint
RUN chmod 0755 /usr/local/bin/reference-runner-entrypoint

WORKDIR /opt/dfk
ENTRYPOINT ["/usr/local/bin/reference-runner-entrypoint"]
