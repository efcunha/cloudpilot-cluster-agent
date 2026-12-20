# syntax=docker/dockerfile:1.7
#
# The image of the CloudPilot outbound agent.
#
# The build is reproducible: SOURCE_DATE_EPOCH fixes the timestamp of the
# wheel and the two base images are pinned by digest. The final stage has
# no shell and no package manager, runs as a non-root user, and the rootfs
# is read-only at runtime (the chart sets readOnlyRootFilesystem).
#
# There is no HEALTHCHECK on purpose: the health of the agent is a file
# and the probe of the chart is an exec that reads it. The agent listens on
# no port.

ARG PYTHON_IMAGE=python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
ARG RUNTIME_IMAGE=gcr.io/distroless/python3-debian12@sha256:2fdb05402a2cf21cf78fdb3ba4c5db167241e9e498140f5bf689d7efb773731f

FROM ${PYTHON_IMAGE} AS builder

ARG SOURCE_DATE_EPOCH=0
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}

WORKDIR /build
COPY pyproject.toml README.md ./
COPY cloudpilot_cluster_agent ./cloudpilot_cluster_agent
RUN python -m pip install --no-cache-dir build==1.2.2 \
    && python -m build --wheel --outdir /dist \
    && python -m pip install --no-cache-dir --target /install /dist/*.whl

FROM ${RUNTIME_IMAGE}

ENV PYTHONPATH=/install \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
COPY --from=builder /install /install
USER 65532:65532
ENTRYPOINT ["/usr/bin/python3", "-m", "cloudpilot_cluster_agent"]
