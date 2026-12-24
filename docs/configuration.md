# Configuration
<!-- agent-hint
covers: command flags, mycroft.conf keys, language choice, multi mode, use from Python
source: ovos_stt_http_server/__main__.py, ovos_stt_http_server/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/http-api.md
-->

This page lists what you can set, and how the server chooses the language of a request.

## Command flags

| Flag | Default | Effect |
|---|---|---|
| `--engine` | required | The STT plugin to run, by its `opm.stt` entry point name. |
| `--lang-engine` | none | A plugin that detects the language in audio. |
| `--host` | `0.0.0.0` | The address that the server listens on. |
| `--port` | `8080` | The port. |
| `--multi` | off | One plugin instance for each language. |
| `--mcp` | off | The [MCP](ai-agents.md) endpoint at `/mcp`. |

`--lang-engine` names an `opm.transformer.audio` plugin that is an `AudioLanguageDetector`.
The faster-whisper package has one:

```bash
ovos-stt-server --engine ovos-stt-plugin-fasterwhisper --lang-engine ovos-audio-transformer-plugin-fasterwhisper
```

The server stops at startup when it cannot load a plugin that a flag names.

## Configuration keys

The server reads the OpenVoiceOS configuration.
The user file is `~/.config/mycroft/mycroft.conf`, or `$XDG_CONFIG_HOME/mycroft/mycroft.conf`.

| Key | Default | Effect |
|---|---|---|
| `stt` | no section for your plugin | `stt.<plugin name>` goes to the plugin that `--engine` names. |
| `lang` | `en-US` | The configured language. |
| `audio_transformers` | none | [Audio transformers](transformers.md) before STT. |
| `utterance_transformers` | see [Transformers](transformers.md) | Utterance transformers after STT. |
| `language.translation_module` | `ovos-translate-plugin-server` | The translator for [`/openai/v1/audio/translations`](api-compatibility.md#openai). |

The defaults come from the configuration file of
[ovos-config](https://github.com/OpenVoiceOS/ovos-config).

The server does not read `stt.module`. The `--engine` flag selects the plugin.

## Language choice

A request names a language, or it asks for `auto`.
`/stt` and `/stt/json` use the configured `lang` when the request names none.
The [compatible routes](api-compatibility.md) have their own defaults.

For `auto`, the server does these steps and stops at the first one that gives a language:

1. An audio transformer that detects the language sets it.
2. The `--lang-engine` plugin detects it. Without that flag, the STT plugin detects it, if the plugin can.
   With `--multi`, only the `--lang-engine` plugin detects it.
3. The server uses `stt.<plugin name>.lang`, and then `lang`.

When no step gives a language, an HTTP route answers 400.
A language that the request names is never replaced.

An HTTP route also answers 400 when the plugin refuses the language with a `ValueError`,
and the plugin has a list of languages without that language.
When the plugin gives no list, the answer is 500.

Two routes are exceptions to these rules.
The AWS batch route answers HTTP 200 with a completed job and an empty transcript.
The vosk WebRTC route transcribes after its HTTP answer, so that answer does not report these errors.

## One instance for each language

With `--multi`, the server loads a plugin instance when a language arrives for the first time.
It sets `lang` in the configuration of that instance.
Each language uses its own memory. The server never removes an instance.

The compatible routes pass the language as the client writes it.
`en` and `en-US` can thus load two instances.

## Use it from Python

```python
import uvicorn
from ovos_stt_http_server import start_stt_server

app, model = start_stt_server("ovos-stt-plugin-fasterwhisper",
                              lang_engine=None, multi=False, enable_mcp=False)
uvicorn.run(app, host="127.0.0.1", port=8080)
```

`app` is a FastAPI application. `model` holds the loaded plugin.

---
[← Index](index.md) · [Home](index.md) · [HTTP API →](http-api.md)
