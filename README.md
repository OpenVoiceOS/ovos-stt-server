# OpenVoiceOS STT server
<!-- agent-hint
covers: what the server does, install, start, plugin configuration, use from OpenVoiceOS
source: pyproject.toml, ovos_stt_http_server/__init__.py, ovos_stt_http_server/__main__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

This server runs an [OpenVoiceOS](https://openvoiceos.org) speech-to-text (STT) plugin as an HTTP service.
A device sends audio to the server, and the server answers with the transcript.
Clients of other STT services, for example the OpenAI SDK, can call the server too.

## Install

```bash
uv pip install --prerelease=allow ovos-stt-http-server
```

`--prerelease=allow` is necessary: these pages describe the prereleases, and the stable release on PyPI is much older.

The package name is `ovos-stt-http-server`. The command is `ovos-stt-server`.

The server runs one STT plugin. Install the plugin next to the server, for example:

```bash
uv pip install --prerelease=allow ovos-stt-plugin-fasterwhisper
```

| Extra | Adds |
|---|---|
| `mcp` | The [MCP](docs/ai-agents.md) endpoint at `/mcp`. It also needs the `--mcp` flag. |
| `audio` | `pydub`, to decode [compressed uploads](docs/audio-formats.md). The host also needs `ffmpeg`. |

```bash
uv pip install --prerelease=allow "ovos-stt-http-server[mcp,audio]"
```

## Start the server

```bash
ovos-stt-server --engine ovos-stt-plugin-fasterwhisper
```

The server listens on `0.0.0.0`, port `8080`. Check it:

```bash
curl http://localhost:8080/status
```

```json
{"status":"ok","plugin":"ovos-stt-plugin-fasterwhisper","lang_plugin":null}
```

Transcribe a recording. `/stt` takes raw 16-bit mono PCM, so convert the file first:

```bash
ffmpeg -i speech.wav -ar 16000 -ac 1 -f s16le speech.pcm
curl --data-binary @speech.pcm "http://localhost:8080/stt?lang=en-US"
```

`/stt/json` takes a WAV file as base64. See the [HTTP API](docs/http-api.md).

The server has no authentication, and it accepts requests from every web origin.
Put an authenticating reverse proxy in front of a server that other networks can reach.

## Configure the plugin

The server reads `mycroft.conf`. It gives the section `stt.<plugin name>` to the plugin that `--engine` names.
It does not read `stt.module`.

```json
{
  "stt": {
    "ovos-stt-plugin-fasterwhisper": {
      "use_cuda": false,
      "compute_type": "int8"
    }
  }
}
```

[Configuration](docs/configuration.md) lists the command flags, the configuration keys and the language rules.

## Use it from OpenVoiceOS

On the OpenVoiceOS device, install the client plugin
[ovos-stt-server-plugin](https://github.com/OpenVoiceOS/ovos-stt-server-plugin):

```bash
uv pip install --prerelease=allow ovos-stt-plugin-server
```

`--prerelease=allow` is necessary: the stable release needs the `SpeechRecognition` package and does not install it.

Then set it in the `mycroft.conf` of the device:

```json
{
  "stt": {
    "module": "ovos-stt-plugin-server",
    "ovos-stt-plugin-server": {
      "urls": ["http://localhost:8080/stt"]
    }
  }
}
```

Replace `localhost` with the address of the server.
Without `urls`, the client plugin sends the audio to public servers.

## Documentation

| Page | What you get there |
|---|---|
| [Configuration](docs/configuration.md) | Command flags, configuration keys, language choice |
| [HTTP API](docs/http-api.md) | The native endpoints and their errors |
| [Compatible APIs](docs/api-compatibility.md) | Routes for the clients of other STT services |
| [Audio formats](docs/audio-formats.md) | The audio that each route reads |
| [Transformers](docs/transformers.md) | Plugins that change the audio or the transcript |
| [AI agents](docs/ai-agents.md) | MCP and UTCP |
| [Containers](docs/custom-container.md) | An image with your plugin |
| [Home Assistant](docs/wyoming-integration.md) | The Wyoming bridge |
| [Redirect a hostname](docs/voice-pihole.md) | DNS and a TLS proxy for apps that you cannot configure |
| [OpenVoiceOS technical manual: STT server](https://openvoiceos.github.io/beta-technical-manual/stt-server/) | The server in the OpenVoiceOS system |

[`examples/`](examples/) holds client scripts.

## Credits

[TigreGótico](https://tigregotico.pt) develops this server for [OpenVoiceOS](https://openvoiceos.org).

[![NGI0 Commons Fund](./ngi.png)](https://nlnet.nl/project/OpenVoiceOS)

This project was funded through the [NGI0 Commons Fund](https://nlnet.nl/commonsfund),
a fund established by [NLnet](https://nlnet.nl) with financial support from the
European Commission's [Next Generation Internet](https://ngi.eu) programme, under
the aegis of [DG Communications Networks, Content and Technology](https://commission.europa.eu/about-european-commission/departments-and-executive-agencies/communications-networks-content-and-technology_en)
under grant agreement No [101135429](https://cordis.europa.eu/project/id/101135429).

## License

[Apache License 2.0](LICENSE.md).
