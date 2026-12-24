# HTTP API
<!-- agent-hint
covers: the native endpoints, their parameters and their errors
source: ovos_stt_http_server/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/api-compatibility.md
-->

This page describes the endpoints of the server itself.
None of them asks for authentication.

| Route | Request | Answer |
|---|---|---|
| `GET /status` | none | `{"status", "plugin", "lang_plugin"}` |
| `POST /stt` | raw PCM bytes | the transcript, as plain text |
| `POST /stt/json` | JSON with base64 audio | `{"text", "lang"}` |
| `POST /lang_detect` | raw PCM bytes | `{"lang", "conf"}` |
| `GET /utcp` | none | the [UTCP manual](ai-agents.md#utcp) |

FastAPI also serves its interactive API page at `/docs`.

## `/stt`

The body is raw mono PCM. The query string gives the format:

| Parameter | Default | Meaning |
|---|---|---|
| `lang` | the configured `lang` | A language tag, or `auto`. |
| `sample_rate` | `16000` | Samples each second. |
| `sample_width` | `2` | Bytes in each sample. |

```bash
curl --data-binary @speech.pcm "http://localhost:8080/stt?lang=auto&sample_rate=16000"
```

`/stt` does not read a WAV header: it reads all the bytes as samples.
The sample rate of a WAV file has no effect. Remove the header, or use `/stt/json`.

## `/stt/json`

Use this endpoint from a client that sends JSON only.

| Field | Default | Meaning |
|---|---|---|
| `audio_b64` | required | Base64 of a WAV file, or of raw mono PCM. |
| `lang` | the configured `lang` | A language tag, or `auto`. |
| `sample_rate` | `16000` | Sample rate of raw PCM. From 1 to 384000. |
| `sample_width` | `2` | Bytes in each sample of raw PCM. From 1 to 4. |

A WAV file uses its own sample rate and width. The server mixes its channels to one.

```bash
printf '{"audio_b64":"%s","lang":"en-US"}' "$(base64 -w0 speech.wav)" |
  curl -H "Content-Type: application/json" -d @- http://localhost:8080/stt/json
```

`lang` in the answer is the language that the server gave to the plugin, never `auto`.

## `/lang_detect`

```bash
curl --data-binary @speech.pcm "http://localhost:8080/lang_detect?valid_langs=en,pt"
```

`valid_langs` is a list of language tags with commas. It is optional.
With one tag, the server answers that tag with `conf` 1.0 and does not read the audio.

Start the server with `--lang-engine` for this endpoint.
Without that flag, the server gives the body bytes to the `detect_language` method of the STT plugin.
A plugin that cannot detect a language answers HTTP 501.
A plugin that needs an audio object, not bytes, can answer HTTP 500.
With `--multi` and no `--lang-engine`, the answer is HTTP 501.

## Errors

| Status | Cause |
|---|---|
| 400 | The server [found no language](configuration.md#language-choice), or the plugin refused a language that its list does not have. |
| 400 | The audio ends in the middle of a sample. |
| 400 | `/stt/json`: the audio is empty, is not base64, or is a WAV file that the server cannot read. |
| 422 | `/stt/json`: a field is missing or out of range. |
| 501 | `/lang_detect`: no language detection. |
| 500 | Other failures of the server or the plugin. |

---
[← Configuration](configuration.md) · [Home](index.md) · [Compatible APIs →](api-compatibility.md)
