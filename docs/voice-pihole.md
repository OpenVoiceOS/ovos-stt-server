# Redirect a cloud STT hostname to this server
<!-- agent-hint
covers: DNS and TLS proxy setup that sends the requests of a cloud STT client to this server
source: ovos_stt_http_server/routers/
generated: no
verify: python3 docs/check_examples.py
see: docs/api-compatibility.md
-->

Use this page when an app calls a cloud STT service and you cannot change its base URL.
You need control of the DNS of your network and of the certificates that the device trusts.

1. In your DNS server, or in `/etc/hosts`, give the hostname of the service the address of your proxy.
2. Make a certificate for that hostname from your own certificate authority.
3. Make the device trust that authority.
4. Run a TLS proxy that sends each path to the path of this server.

An app that pins the certificate of the service cannot be redirected.

## Paths

| Hostname | Path from the client | Path on this server |
|---|---|---|
| `api.openai.com` | `/v1/audio/` | `/openai/v1/audio/` |
| `api.groq.com` | `/openai/v1/audio/` | `/groq/openai/v1/audio/` |
| `api.deepgram.com` | `/v1/listen` | `/deepgram/v1/listen` |
| `speech.googleapis.com` | `/v1/speech:recognize` | `/google/v1/speech:recognize` |
| `api.assemblyai.com` | `/v2/` | `/assemblyai/v2/` |
| `api.gladia.io` | `/v2/` | `/gladia/v2/` |
| `api.gladia.io` | `/gladia/` | `/gladia/` |
| `asr.api.speechmatics.com` | `/v2/` | `/speechmatics/v2/` |
| `<region>.stt.speech.microsoft.com` | `/speech/recognition/conversation/cognitiveservices/v1` | `/azure-stt/cognitiveservices/v1` |
| `transcribe.<region>.amazonaws.com` | `/` | `/aws/transcribe` |
| `transcribe.<region>.amazonaws.com` | `/aws/` | `/aws/` |
| `api.<region>.speech-to-text.watson.cloud.ibm.com` | `/v1/recognize` | `/watson/speech-to-text/v1/recognize` |
| `api.elevenlabs.io` | `/v1/speech-to-text` | `/elevenlabs/v1/speech-to-text` |
| `api.wit.ai` | `/speech` | `/wit/speech` |
| `www.google.com` | `/speech-api/` | `/speech-api/` |

Gladia and AWS answers hold URLs that the client opens. These URLs have the paths of this server.
For this reason, the table has a `/gladia/` row and an `/aws/` row.
A client can use more paths than this table shows. Check its requests in the log of the proxy.

## nginx example

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen 443 ssl;
    server_name api.deepgram.com;
    ssl_certificate     /etc/ssl/private/api.deepgram.com.crt;
    ssl_certificate_key /etc/ssl/private/api.deepgram.com.key;

    location /v1/listen {
        proxy_pass         http://127.0.0.1:8080/deepgram/v1/listen;
        proxy_http_version 1.1;
        proxy_set_header   Upgrade $http_upgrade;
        proxy_set_header   Connection $connection_upgrade;
        proxy_set_header   Host $host;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
    location / { return 404; }
}
```

The `Upgrade` lines are necessary for WebSocket routes.

## Shared hostnames

`www.google.com` serves much more than speech.
If you redirect it, the proxy must send all other paths to the real service, or they stop.

---
[← Home Assistant](wyoming-integration.md) · [Home](index.md)
