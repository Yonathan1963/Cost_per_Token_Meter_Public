# syntax=docker/dockerfile:1
# One image, several roles: api | worker | collector | migrate | seed | simulator
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip && pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.12-slim
ARG VERSION=0.2.0
LABEL org.opencontainers.image.title="cost-per-token-meter" \
      org.opencontainers.image.description="Metering, cost allocation and billing per token (draft)" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin ctm
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
WORKDIR /app
COPY db/migrations ./db/migrations
COPY workbook-template ./workbook-template
USER 10001
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8080/healthz/live', timeout=2)" || exit 1
ENTRYPOINT ["ctm"]
CMD ["api"]
