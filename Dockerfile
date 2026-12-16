# KinyaPractical: the `kp` tool in a fixed environment.
# The project folder is mounted at /work by docker-compose.yml, so data, config and runs
# are read from (and reports written to) your own copy of the repository.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE requirements.lock ./
COPY src ./src
RUN pip install --no-cache-dir -c requirements.lock .

WORKDIR /work
ENTRYPOINT ["kp"]
CMD ["reproduce"]
