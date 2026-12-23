FROM python:3.15-slim

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

RUN pip install --no-cache-dir .

# Run unprivileged: a compromised service must not be root in its container.
RUN useradd --system --no-create-home --uid 10001 app
USER app

CMD ["python", "-m", "collector.main"]
