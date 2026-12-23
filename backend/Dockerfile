# base: Python plus the libraries the app needs
FROM python:3.12-slim AS base
RUN pip install --no-cache-dir uv==0.14.0
ENV UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1
# Use the price list that ships with LiteLLM, so the same version always gives the same costs
ENV LITELLM_LOCAL_MODEL_COST_MAP=True
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY app ./app

# test: adds pytest, ruff, mypy and the tests. Used by `make test` and `make lint`
FROM base AS test
RUN uv sync --locked
COPY sandbox ./sandbox
COPY tests ./tests
CMD ["pytest"]

# sandbox: runs Python that a model wrote. It holds nothing but Python and one file
FROM python:3.12-slim AS sandbox
# Group 10001 is the user that runs the programs. It gets no access to the socket, and others do.
RUN mkdir /run/sandbox && chown root:10001 /run/sandbox && chmod 0705 /run/sandbox
COPY sandbox/server.py /server.py
CMD ["python", "-I", "/server.py"]

# runtime: what `make up` runs, as a user without admin rights
FROM base AS runtime
RUN useradd --system app
USER app
EXPOSE 8000
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
