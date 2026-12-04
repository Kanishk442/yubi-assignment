FROM python:3.11.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml README.md SUBMISSION.md ./
RUN pip install --no-cache-dir --upgrade pip==24.0 && \
    pip install --no-cache-dir ".[dev]"

COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/
COPY benchmarks/ ./benchmarks/
COPY Makefile ./

CMD ["make", "run"]
