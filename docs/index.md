# OpenVoiceOS STT server documentation
<!-- agent-hint
covers: the list of documentation pages in reading order
source: ovos_stt_http_server/
generated: no
verify: python3 docs/check_examples.py
see: ../README.md
-->

These pages show how to run an OpenVoiceOS speech-to-text plugin as a network service.
To install and start the server, read the [README](../README.md).

| Page | What you get there |
|---|---|
| [Configuration](configuration.md) | Command flags, configuration keys, language choice, use from Python |
| [HTTP API](http-api.md) | `/status`, `/stt`, `/stt/json`, `/lang_detect` and their errors |
| [Compatible APIs](api-compatibility.md) | Routes for the clients of other STT services |
| [Audio formats](audio-formats.md) | The audio that each route reads |
| [Transformers](transformers.md) | Plugins that change the audio or the transcript |
| [AI agents](ai-agents.md) | A transcription tool over MCP and UTCP |
| [Containers](custom-container.md) | An image with your plugin |
| [Home Assistant](wyoming-integration.md) | The Wyoming bridge |
| [Redirect a hostname](voice-pihole.md) | DNS and a TLS proxy for apps that you cannot configure |
