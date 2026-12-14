FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
# Build NumPy with a baseline compatible with older x86-64 virtual CPUs.
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && pip install --no-cache-dir --no-binary=numpy 'numpy==2.4.3' \
       -Csetup-args=-Dcpu-baseline=none \
    && pip install --no-cache-dir . 'numpy==2.4.3' \
    && apt-get purge -y --auto-remove build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY app ./app
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/app", "--reload-include", "*.html"]
