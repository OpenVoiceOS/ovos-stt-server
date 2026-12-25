# Audio formats
<!-- agent-hint
covers: the audio encodings that each route reads
source: ovos_stt_http_server/audio_utils.py, ovos_stt_http_server/routers/
generated: no
verify: python3 docs/check_examples.py
see: docs/api-compatibility.md
-->

The routes do not read the same formats. Check your route before you send audio.

"PCM" on this page is 16-bit mono PCM. When a route reads no sample rate, send 16 kHz.

## File formats

| Route | WAV | Compressed files | Other bytes |
|---|---|---|---|
| `/stt` | header read as samples | no | PCM at `sample_rate` and `sample_width` |
| `/stt/json`, MCP `transcribe` | yes | no | PCM at `sample_rate` and `sample_width` |
| OpenAI, Groq, ElevenLabs | yes | yes | PCM; HTTP 400 if the file name ends in `.wav` |
| whisper.cpp | yes | yes, by the file extension | a file with no extension must be WAV |
| Azure REST | yes | no | HTTP 500 |
| IBM Watson REST | yes | no | PCM |
| Wit.ai | yes | no | PCM; `audio/raw` gives `rate` and `bits` |
| Google | yes | no | PCM at `sampleRateHertz` |
| AssemblyAI REST | yes | no | PCM |
| AWS batch | yes, in a `data:` URI | no | empty transcript |
| Chromium | yes | FLAC (default), OGG, MP3, by `Content-Type` | `l16` or `x-raw` is PCM at `rate` |
| Deepgram REST, Gladia, Speechmatics batch | header read as samples | no | PCM |

Some client SDKs and example scripts send a WAV file to a route that reads PCM only.
The header is then a short noise at the start.
A WAV file at another sample rate gives a wrong transcript on those routes.

## WAV files

`/stt/json`, MCP, OpenAI, Groq and ElevenLabs accept integer samples of 8, 16, 24 or 32 bits.
They accept the extensible WAV header with integer samples too.
They average the channels to one and give 16-bit audio to the plugin.
A WAV file with float samples is refused.

## Compressed files

The OpenAI, Groq and ElevenLabs routes decode these extensions:

`aac`, `flac`, `m4a`, `mp3`, `mp4`, `mpeg`, `mpga`, `oga`, `ogg`, `opus`, `webm`

These routes also find FLAC, OGG, MP3, MP4 and WebM data without an extension.
They need `pydub` and `ffmpeg` on the server:

```bash
uv pip install --prerelease=allow "ovos-stt-http-server[audio]"
```

Without one of the two, the answer is HTTP 501.
The whisper.cpp route answers HTTP 501 without `pydub`.
Chromium needs `pydub` to decode. Without it, the server reads the bytes as PCM.

## WebSocket routes

WebSocket routes read raw 16-bit PCM. The client gives the sample rate as follows:

| Route | Sample rate |
|---|---|
| Deepgram, AssemblyAI, Kaldi | `sample_rate` in the query string |
| Speechmatics | `audio_format.sample_rate` in `StartRecognition` |
| IBM Watson | `rate=` in `content-type` of the `start` message |
| AWS streaming | `sample-rate` in the query string |
| vosk | `config.sample_rate` |
| Azure | always 16000 |

The default is 16000.

---
[← Compatible APIs](api-compatibility.md) · [Home](index.md) · [Transformers →](transformers.md)
