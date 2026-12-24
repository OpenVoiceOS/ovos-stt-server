# AGENTS.md

This repository is a FastAPI server that runs one OpenVoiceOS STT plugin as an HTTP service.
It also has routes that imitate the APIs of other STT services.
The package is `ovos-stt-http-server`, and the command is `ovos-stt-server`.
It registers no plugin entry point.

## Map

| Path | Content |
|---|---|
| `ovos_stt_http_server/__init__.py` | Model containers, transformer chains, native endpoints, `create_app()`, `start_stt_server()`. |
| `ovos_stt_http_server/__main__.py` | Command flags, starts uvicorn. |
| `ovos_stt_http_server/routers/` | One file for each imitated API, with a `make_*_router(model)` factory. |
| `ovos_stt_http_server/audio_utils.py` | WAV and compressed audio decoding. |
| `ovos_stt_http_server/mcp_server.py` | The MCP `transcribe` tool. |
| `ovos_stt_http_server/utcp.py` | The UTCP manual. |
| `ovos_stt_http_server/vosk_grpc_server.py`, `vosk_mqtt_server.py` | Bridges that the command does not start. |
| `ovos_stt_http_server/proto/` | Generated gRPC code. Do not edit it. |
| `test/unittests/`, `test/end2end/`, `test/integration/` | Tests. |
| `examples/` | Client scripts. |
| `docs/` | User documentation. `docs/check_examples.py` compares it with the source. |

`routers/utcp.py`, `build_mcp_server` and `mount_mcp_on_fastapi` are deprecated names. Do not use them in new code.

## Setup and test

```bash
uv venv
uv pip install --python .venv/bin/python --prerelease=allow -e ".[audio,test,mcp]"
.venv/bin/pytest test
.venv/bin/pytest test/unittests --cov=ovos_stt_http_server
python3 docs/check_examples.py
```

The tests need `flac` and `ffmpeg` on the host.

## CI

| Workflow | What it does |
|---|---|
| `.github/workflows/build-tests.yml` | Runs `test` on each Python version of its matrix, with the extras `audio,test,mcp`. |
| `.github/workflows/coverage.yml` | Runs `test/unittests` and requires 90 percent coverage. |
| `.github/workflows/lint.yml` | The shared lint workflow of `OpenVoiceOS/gh-automations`. |
| `.github/workflows/license_check.yml`, `pip_audit.yml`, `repo-health.yml` | Shared dependency and repository checks. |

No workflow runs `docs/check_examples.py`. Run it after a change of a route, a flag or a default.

## Rules

- A test enforces that a language that a request names wins over a detected language.
- A test enforces that the string `auto` does not reach the STT engine.
- A test enforces that the UTCP manual lists the tools `stt`, `lang_detect` and `status`.
- `dev` is the work branch, and a merge to it publishes an alpha (`release_workflow.yml`).
- Do not edit `ovos_stt_http_server/version.py`. The release workflows write it.
- A push to `master` publishes a stable release (`publish_stable.yml`).
