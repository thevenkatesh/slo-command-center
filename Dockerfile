FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir .

EXPOSE 8010

ENTRYPOINT ["python", "-m", "slo_command_center"]
CMD ["--host", "0.0.0.0", "--port", "8010", "--db-path", "/data/slo-command-center.db"]
