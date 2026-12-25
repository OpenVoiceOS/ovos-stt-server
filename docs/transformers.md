# Transformers
<!-- agent-hint
covers: audio and utterance transformer plugins around the transcription
source: ovos_stt_http_server/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/configuration.md
-->

Transformer plugins change the audio before STT, or the transcript after STT.
They run on every route that transcribes, the WebSocket routes and MCP included.
They do not run on `/lang_detect`.

- An **audio transformer** gets the audio first. A language detector in this chain sets the language of an `auto` request.
- An **utterance transformer** gets the transcript. The client receives its result.

When the utterance transformers return an empty list, the client receives the transcript from before them.
For this reason, `ovos-utterance-cancel-plugin` does not remove a transcript on this server.

## Configuration

The server loads a plugin when its name is in the section and the plugin is installed.

```json
{
  "audio_transformers": {
    "ovos-audio-transformer-plugin-fasterwhisper": {}
  },
  "utterance_transformers": {
    "ovos-utterance-corrections-plugin": {}
  }
}
```

The default OpenVoiceOS configuration names three utterance transformers:
`ovos-utterance-normalizer`, `ovos-utterance-cancel-plugin` and `ovos-utterance-corrections-plugin`.
The server runs each one that is installed in its environment.
To stop one, set `"active": false` in its section:

```json
{
  "utterance_transformers": {
    "ovos-utterance-normalizer": {"active": false}
  }
}
```

The server reads the `audio_transformers` key at the top level only.
It does not read `listener.audio_transformers`.

The plugins run in the order of their priority, the lowest number first.
An `"order"` list in a section replaces the priorities. A plugin that is not in the list does not run.
With `--multi`, all languages share one set of transformers.

## Server or device

A transcript that the server changed looks like the raw STT result to the client.
Use a server transformer for a change that all clients must get, for example product names.

Put a transformer for one microphone on that device.
Do not run the same text plugin on the server and in the OpenVoiceOS system that calls it.
The plugin would run two times.

---
[← Audio formats](audio-formats.md) · [Home](index.md) · [AI agents →](ai-agents.md)
