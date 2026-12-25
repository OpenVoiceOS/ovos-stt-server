# Containers
<!-- agent-hint
covers: a container image with the server and one STT plugin
source: pyproject.toml, ovos_stt_http_server/__main__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/configuration.md
-->

Use this page to build a container image with the server and your STT plugin.

## Dockerfile

```dockerfile
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv && uv pip install --system --no-cache --prerelease=allow \
    "ovos-stt-http-server[audio]" \
    ovos-stt-plugin-fasterwhisper

ENV XDG_CONFIG_HOME=/config
EXPOSE 8080

ENTRYPOINT ["ovos-stt-server"]
CMD ["--engine", "ovos-stt-plugin-fasterwhisper"]
```

For another plugin, change the package name and the `--engine` value.
For MCP, install the `mcp` extra too, and add `"--mcp"` to `CMD`.

## Run

With this image, the server reads `/config/mycroft/mycroft.conf`.
Put your `mycroft.conf` in a `config` folder and mount that folder:

```bash
docker build -t my-stt-server .
docker run -p 8080:8080 -v "$PWD/config:/config/mycroft" my-stt-server
curl http://localhost:8080/status
```

## Compose

```yaml
services:
  ovos-stt:
    build: .
    ports:
      - "8080:8080"
    volumes:
      - ./config:/config/mycroft
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python3", "-c",
             "import urllib.request; urllib.request.urlopen('http://localhost:8080/status')"]
```

```bash
docker compose up --build
```

The [ovos-docker-stt](https://github.com/OpenVoiceOS/ovos-docker-stt) repository has
container files for some STT plugins.

---
[← AI agents](ai-agents.md) · [Home](index.md) · [Home Assistant →](wyoming-integration.md)
