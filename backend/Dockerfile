FROM public.ecr.aws/docker/library/python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS build

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_ROOT_USER_ACTION=ignore

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

WORKDIR /src
COPY pyproject.toml requirements.lock ./
RUN python -c "import pathlib, tomllib; project = tomllib.loads(pathlib.Path('pyproject.toml').read_text())['project']; pathlib.Path('requirements.txt').write_text('\n'.join(project['dependencies']) + '\n')" \
    && pip install --only-binary=:all: --constraint requirements.lock --requirement requirements.txt

COPY app ./app
RUN printf 'setuptools==84.2.1 --hash=sha256:ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2\n' > build-requirements.txt \
    && pip install --require-hashes --only-binary=:all: --requirement build-requirements.txt \
    && pip install --no-deps --no-build-isolation . \
    && pip uninstall --yes setuptools

FROM public.ecr.aws/docker/library/python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FORWARDED_ALLOW_IPS=127.0.0.1 \
    WEB_CONCURRENCY=1

RUN groupadd --system --gid 10001 bodha \
    && useradd --system --uid 10001 --gid bodha --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin bodha

COPY --from=build /opt/venv /opt/venv
WORKDIR /app
ADD --checksum=sha256:90a6f1a7978a1b1b096dca6c57511ca48d3b8cf052f8e704baf358f34ea2f21b --chmod=644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /app/rds-global-bundle.pem
COPY alembic.ini docker-entrypoint.sh ./
COPY alembic ./alembic

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]

ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["api"]
