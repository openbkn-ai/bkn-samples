# syntax=docker/dockerfile:1
# Build context: ecommerce-admin checkout. Named context "adapter": this folder.
FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt requirements.lock.txt ./
RUN python -m pip install --no-cache-dir -c requirements.lock.txt -r requirements.txt && python -m pip check
COPY app/ app/
COPY --from=adapter entrypoint.py progress.py sample.toml ./
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "entrypoint:application", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
