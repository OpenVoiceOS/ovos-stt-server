# AI agents: MCP and UTCP
<!-- agent-hint
covers: the MCP transcribe tool, the UTCP manual, client setup
source: ovos_stt_http_server/mcp_server.py, ovos_stt_http_server/utcp.py
generated: no
verify: python3 docs/check_examples.py
see: docs/http-api.md
-->

Use this page to give an AI agent a speech-to-text tool that runs on your server.

- **MCP** (Model Context Protocol): the server has one tool, `transcribe`, at `/mcp`.
- **UTCP** (Universal Tool Calling Protocol): the server describes its HTTP endpoints at `/utcp`.

## Start the server with MCP

```bash
uv pip install --prerelease=allow "ovos-stt-http-server[mcp]" ovos-stt-plugin-fasterwhisper
ovos-stt-server --engine ovos-stt-plugin-fasterwhisper --mcp
```

The extra alone does not add `/mcp`: the `--mcp` flag does.
With the flag and without the extra, the server starts without `/mcp` and logs a warning.

## Connect a client

The MCP endpoint is `http://localhost:8080/mcp`, with the streamable HTTP transport.
There is no SSE endpoint.

Claude Code:

```bash
claude mcp add --transport http ovos-stt http://localhost:8080/mcp
```

Claude Desktop, through the [`mcp-remote`](https://www.npmjs.com/package/mcp-remote) bridge (needs Node.js).
For a server that is not on `localhost`, add `"--allow-http"` to `args`, or use HTTPS.

```json
{
  "mcpServers": {
    "ovos-stt": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8080/mcp"]
    }
  }
}
```

opencode, in `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "ovos-stt": {"type": "remote", "url": "http://localhost:8080/mcp", "enabled": true}
  }
}
```

Mistral Vibe, in `~/.vibe/config.toml`:

```toml
[[mcp_servers]]
name = "ovos-stt"
transport = "streamable-http"
url = "http://localhost:8080/mcp"
```

An OpenVoiceOS persona or agent, with a toolbox from
[ovos-tool-adapters](https://github.com/OpenVoiceOS/ovos-tool-adapters):

```json
{
  "toolboxes": ["ovos-mcp-toolbox"],
  "ovos-mcp-toolbox": {"transport": "http", "url": "http://localhost:8080/mcp", "timeout": 30}
}
```

## Send audio with the MCP client

The `transcribe` tool decodes a WAV file. It reads all other bytes as raw mono PCM.
Convert other formats first:

```bash
ffmpeg -i memo.mp3 -ar 16000 -ac 1 -c:a pcm_s16le memo.wav
```

```bash
uv pip install "mcp>=2.3.0"
```

```python
import asyncio
import base64

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    async with streamable_http_client("http://localhost:8080/mcp") as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            with open("memo.wav", "rb") as f:
                audio_b64 = base64.b64encode(f.read()).decode()
            result = await session.call_tool("transcribe", {"audio_b64": audio_b64, "lang": "en-US"})
            print(result.content[0].text)


asyncio.run(main())
```

## The `transcribe` tool

| Argument | Default | Meaning |
|---|---|---|
| `audio_b64` | none | Base64 of a WAV file or of raw PCM. |
| `audio_path` | none | Path of a WAV or raw PCM file on the server machine. |
| `lang` | `"auto"` | A language tag, or `auto`. |
| `sample_rate` | `16000` | Sample rate of raw PCM. |
| `sample_width` | `2` | Bytes in each sample of raw PCM. |

Give `audio_b64` or `audio_path`. With both, the tool uses `audio_path`.
It returns the transcript as text, or an empty string.
`auto` follows the [language choice](configuration.md#language-choice) of the server.

## UTCP

`GET /utcp` returns a UTCP 1.0 manual. It needs no extra and no flag.

| Tool | HTTP call | Arguments | Returns |
|---|---|---|---|
| `stt` | `POST /stt/json` | `body`: the [JSON fields](http-api.md#sttjson) | `text`, `lang` |
| `lang_detect` | `POST /lang_detect` | `body`: raw PCM; `valid_langs`: optional | `lang`, `conf` |
| `status` | `GET /status` | none | `status`, `plugin`, `lang_plugin` |

A UTCP client adds the manual name to a tool name, for example `ovos_stt.stt`.

```bash
uv pip install "utcp>=1.2.0" "utcp-http>=1.1.14"
```

```python
import asyncio
import base64

from utcp.data.utcp_client_config import UtcpClientConfig
from utcp.utcp_client import UtcpClient


async def main():
    client = await UtcpClient.create(config=UtcpClientConfig(manual_call_templates=[{
        "name": "ovos_stt",
        "call_template_type": "http",
        "http_method": "GET",
        "url": "http://localhost:8080/utcp",
    }]))
    with open("speech.wav", "rb") as f:
        audio_b64 = base64.b64encode(f.read()).decode()
    print(await client.call_tool("ovos_stt.stt", {"body": {"audio_b64": audio_b64, "lang": "en-US"}}))


asyncio.run(main())
```

An OpenVoiceOS persona or agent uses the UTCP toolbox:

```json
{
  "toolboxes": ["ovos-utcp-toolbox"],
  "ovos-utcp-toolbox": {
    "utcp_config": {
      "manual_call_templates": [
        {"name": "ovos_stt", "call_template_type": "http",
         "url": "http://localhost:8080/utcp", "http_method": "GET"}
      ]
    },
    "timeout": 30
  }
}
```

The `utcp-http` client accepts plain HTTP for a loopback address only.
For another address, put the server behind HTTPS.

## Behind a reverse proxy

The tool URLs in the manual come from the request for `/utcp`.
Configure the proxy as follows:

1. Send the public host name in the `Host` header.
2. Send the scheme in `X-Forwarded-Proto`.
3. If the proxy does not connect from `127.0.0.1`, set `FORWARDED_ALLOW_IPS` to its address for the server process.
4. Serve the server at the root of the host, not under a path.

## Security

MCP and UTCP have no authentication. A client that can connect to the port can use them.
With `audio_path`, an MCP client makes the server open a file on the server machine.
Give `/mcp` only to clients that you trust, and put an authenticating proxy in front of the server.

---
[← Transformers](transformers.md) · [Home](index.md) · [Containers →](custom-container.md)
