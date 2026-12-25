# Compatible APIs
<!-- agent-hint
covers: the routes that imitate other STT services, client setup, limits
source: ovos_stt_http_server/routers/, ovos_stt_http_server/__init__.py, ovos_stt_http_server/vosk_grpc_server.py, ovos_stt_http_server/vosk_mqtt_server.py
generated: no
verify: python3 docs/check_examples.py
see: docs/audio-formats.md
-->

The server imitates the APIs of other STT services.
A client of one of these APIs can use your plugin when you change its base URL.

These rules apply to all the routes:

- The server accepts a key or a token and does not check it.
- The plugin does the transcription. A model name from the client does not select a model.
- The server gives no real word times and no real confidence values.
- A WebSocket route keeps the audio until the client ends the stream, and then transcribes it one time. There is no transcript before the end of the audio. A partial message, on a route that sends one, is empty or holds the full transcript.
- Job results stay in the memory of the server process. A restart removes them.

## Routes

"Language" is what the server uses when the request names none.
`auto` follows the [language choice](configuration.md#language-choice).

| Service | Routes | Language |
|---|---|---|
| OpenAI | `POST /openai/v1/audio/transcriptions`, `POST /openai/v1/audio/translations` | `auto` |
| Groq | `POST /groq/openai/v1/audio/transcriptions` | `auto` |
| Deepgram | `POST /deepgram/v1/listen`, `WS /deepgram/v1/listen` | `en` |
| Google Cloud Speech v1 | `POST /google/v1/speech:recognize` | `en-US` |
| AssemblyAI | `POST /assemblyai/v2/upload`, `POST /assemblyai/v2/transcript`, `GET /assemblyai/v2/transcript/{transcript_id}`, `WS /assemblyai/v2/realtime/ws`, `WS /assemblyai/v3/ws` | `en`; the WebSocket routes always use `en` |
| Gladia | `POST /gladia/v2/upload`, `POST /gladia/v2/transcription`, `GET /gladia/v2/transcription/{job_id}` | `auto` |
| Speechmatics | `POST /speechmatics/v2/jobs`, `GET /speechmatics/v2/jobs`, `GET /speechmatics/v2/jobs/{job_id}`, `GET /speechmatics/v2/jobs/{job_id}/transcript`, `DELETE /speechmatics/v2/jobs/{job_id}`, `WS /speechmatics/v2/rt/{language}` | `en` |
| Azure Speech | `POST /azure-stt/cognitiveservices/v1`, `WS /azure-stt/cognitiveservices/v1` | `en-US` |
| AWS Transcribe | `POST /aws/transcribe`, `GET /aws/transcribe/results/{job_name}`, `WS /aws/transcribestreaming/stream-transcription` | `en-US` |
| IBM Watson | `POST /watson/speech-to-text/v1/recognize`, `WS /watson/speech-to-text/v1/recognize` | `en-US` |
| ElevenLabs Scribe | `POST /elevenlabs/v1/speech-to-text` | `auto` |
| Wit.ai | `POST /wit/speech` | always `auto` |
| Chromium Web Speech | `POST /speech-api/v2/recognize` | `en-US` |
| whisper.cpp server | `POST /whisper-cpp/inference`, `POST /whisper-cpp/v1/audio/transcriptions` | `auto` |
| vosk-server WebSocket | `WS /vosk`, `WS /vosk/` | always `en` |
| vosk-server WebRTC | `POST /vosk-webrtc/offer` | always `auto` |
| Kaldi GStreamer server | `WS /client/ws/speech`, `WS /client/ws/status` | `en` |

[Audio formats](audio-formats.md) gives the audio that each route reads.

## Client setup

The scripts in [`examples/`](../examples/) use these settings. Replace `localhost` as necessary.

| Client | Setting | Example |
|---|---|---|
| `openai` | `base_url="http://localhost:8080/openai/v1"` | [openai_whisper_example.py](../examples/openai_whisper_example.py) |
| `groq` | `base_url="http://localhost:8080/groq"` | [groq_example.py](../examples/groq_example.py) |
| `deepgram-sdk` | environment `base` and `production`: `http://localhost:8080/deepgram` | [deepgram_example.py](../examples/deepgram_example.py) |
| `assemblyai` | `aai.settings.base_url = "http://localhost:8080/assemblyai"` | [assemblyai_example.py](../examples/assemblyai_example.py) |
| `elevenlabs` | `base_url="http://localhost:8080/elevenlabs"` | [elevenlabs_scribe_example.py](../examples/elevenlabs_scribe_example.py) |
| `boto3` | `endpoint_url="http://localhost:8080/aws/transcribe"` | [aws_transcribe_example.py](../examples/aws_transcribe_example.py) |
| `ibm-watson` | `set_service_url("http://localhost:8080/watson/speech-to-text")` | [ibm_watson_example.py](../examples/ibm_watson_example.py) |
| `speechmatics-batch` | `url="http://localhost:8080/speechmatics/v2"` | [speechmatics_example.py](../examples/speechmatics_example.py) |
| `wit` | `WIT_URL=http://localhost:8080/wit`, set before the import | [wit_ai_example.py](../examples/wit_ai_example.py) |
| `ovos-stt-plugin-chromium` | replace the host of `requests.post` | [chromium_example.py](../examples/chromium_example.py) |
| HTTP | `http://localhost:8080/whisper-cpp/inference` | [whisper_cpp_example.py](../examples/whisper_cpp_example.py) |
| HTTP | `http://localhost:8080/azure-stt/cognitiveservices/v1` | [azure_stt_example.py](../examples/azure_stt_example.py) |
| HTTP | `http://localhost:8080/gladia` | [gladia_example.py](../examples/gladia_example.py) |

The official Azure Speech SDK needs a `wss://` address. Put a TLS proxy in front of the server.

The `google-cloud-speech` SDK sends requests to the host root.
Add the `/google` prefix to each request:

```python
from urllib.parse import urlparse

from google.auth.credentials import AnonymousCredentials
from google.auth.transport.requests import AuthorizedSession
from google.cloud import speech_v1

original = AuthorizedSession.request


def rewrite(self, method, url, *args, **kwargs):
    parsed = urlparse(url)
    url = "http://localhost:8080/google" + parsed.path
    if parsed.query:
        url += "?" + parsed.query
    return original(self, method, url, *args, **kwargs)


AuthorizedSession.request = rewrite
client = speech_v1.SpeechClient(credentials=AnonymousCredentials(),
                                client_options={"api_endpoint": "localhost:8080"},
                                transport="rest")
```

## OpenAI

`file` and `model` are required form fields.
`response_format` is `json`, `text`, `verbose_json`, `srt` or `vtt`. Other values answer HTTP 422.
`verbose_json` holds one segment for the whole recording.

`/openai/v1/audio/translations` transcribes the audio, then translates the text to English.
The translator is the plugin in `language.translation_module`.
The server package does not install that plugin. Install it next to the server.
The default translator, `ovos-translate-plugin-server`, can send the text to public servers.

When no translator loads, or the translation fails, the route answers HTTP 200 with the text that is not translated.
The `verbose_json` answer then still says `en`.
The translator gets the language that the server chose.
For speech in a language that is not the configured one, the server must detect the language.
Use an STT plugin that can detect it, or start the server with `--lang-engine`.
With `--multi`, only `--lang-engine` detects the language.

## Notes for other routes

| Service | Note |
|---|---|
| IBM Watson | The language is the part of the `model` value before `_`. |
| Groq | `response_format` is `json`, `verbose_json` or `text`. The JSON answer adds `x_groq`. |
| ElevenLabs | The answer says `language_code: "en"` when the request names no language. |
| Gladia | The upload field is `audio`. The job is `done` when you create it. The `languages` list says `en` when the request names no language. |
| Speechmatics | A job is done when you submit it. Each word gets a time slot of 0.5 seconds. |
| AssemblyAI | Send base64 `audio`, or the URL from `/v2/upload`. Another `audio_url` gives status `error`. |
| AWS batch | Only a `data:` URI with a WAV file is read. Another URI, for example S3, gives a completed job with an empty transcript. |
| AWS streaming | A plain WebSocket, not the AWS event stream. An empty binary frame or `{"eventType":"EndStream"}` ends the audio. |
| Google | Send `audio.content`. `audio.uri` answers HTTP 400. |
| Chromium | The answer is two lines of JSON. An empty transcript gives the first line only. |
| whisper.cpp | `response_format=text` gives plain text. `translate`, `prompt` and `temperature` have no effect. |
| vosk WebSocket | Send `{"eof": 1}` to end. The server sends an empty `partial` after each audio frame. |
| Kaldi GStreamer | Send the text `EOS` to end. |

### vosk WebRTC

This route needs `aiortc`. Without it, the server starts without the route.

```bash
uv pip install aiortc
```

## Bridges that you start from Python

The package also has a vosk gRPC service and a vosk MQTT bridge.
The `ovos-stt-server` command does not start them and has no flag for them.

The gRPC service listens without TLS, on port 50051 by default:

```bash
uv pip install "grpcio>=1.80.0" "protobuf>=6.31.1"
```

```python
from ovos_stt_http_server import ModelContainer
from ovos_stt_http_server.vosk_grpc_server import run_grpc_server_blocking

run_grpc_server_blocking(ModelContainer("ovos-stt-plugin-fasterwhisper"), port=50051)
```

The MQTT bridge connects to your broker:

```bash
uv pip install paho-mqtt
```

```python
import time

from ovos_stt_http_server import ModelContainer
from ovos_stt_http_server.vosk_mqtt_server import VoskMQTTBridge

bridge = VoskMQTTBridge(ModelContainer("ovos-stt-plugin-fasterwhisper"),
                        pid="demo", broker_host="127.0.0.1", broker_port=1883)
bridge.start()
while True:
    time.sleep(60)
```

| MQTT topic | Payload |
|---|---|
| `demo/lang` | The language for the next audio. The default is `en`. |
| `demo/stream/voice` | 16-bit mono PCM, at 16 kHz by default. |
| `demo/stop` | Ends the audio. |
| `demo/finalTranscribe` | The bridge publishes `{"text": ...}` here. |

[vosk_grpc_example.py](../examples/vosk_grpc_example.py) and
[vosk_mqtt_example.py](../examples/vosk_mqtt_example.py) are clients for these bridges.

---
[← HTTP API](http-api.md) · [Home](index.md) · [Audio formats →](audio-formats.md)
