# Reusable CLI image; the optional test target adds the development dependencies.
FROM python:3.12-slim-bookworm AS cli

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    MPLBACKEND=Agg

RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/openuhi
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
RUN python -m pip install --no-cache-dir . \
    && mkdir -p /output /work/output

WORKDIR /work
ENTRYPOINT ["openuhi"]
CMD ["--help"]

FROM cli AS test
WORKDIR /opt/openuhi
COPY tests/ ./tests/
RUN python -m pip install --no-cache-dir ".[dev]"

FROM cli AS runtime
