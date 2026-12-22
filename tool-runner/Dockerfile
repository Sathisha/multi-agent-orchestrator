# Tool runner: receives tool calls from the backend and starts one sandbox
# container per call through the Docker CLI. It holds no database or LLM
# credentials. It needs the engine socket, so keep it off any network except
# the internal one it shares with the backend.
FROM docker:29-cli@sha256:cc8dfc3346c62e18fef4a763004e6a4a09edbe23c2796b5a531bc416fea27439

RUN apk add --no-cache python3 \
    # Egress events per call (egress_events.py). A named volume mounted here
    # starts with this owner, so the proxy (UID 65534) can write and the
    # runner (root) can read and delete.
    && mkdir -p /var/lib/tool-egress \
    && chown 65534:65534 /var/lib/tool-egress \
    && chmod 0750 /var/lib/tool-egress

WORKDIR /srv
COPY runner/ /srv/runner/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"

ENTRYPOINT ["python3", "-m", "runner.server"]
