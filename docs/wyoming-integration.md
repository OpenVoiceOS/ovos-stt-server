# Home Assistant
<!-- agent-hint
covers: how Home Assistant reaches this server through the Wyoming bridge
source: ovos_stt_http_server/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: docs/http-api.md
-->

Home Assistant talks to speech services with the
[Wyoming protocol](https://github.com/rhasspy/wyoming). This server does not speak that protocol.

[wyoming-ovos-stt](https://github.com/OpenVoiceOS/wyoming-ovos-stt) does.
It runs an OVOS STT plugin, so give it the client plugin of this server:

1. Start this server.

   ```bash
   ovos-stt-server --engine ovos-stt-plugin-fasterwhisper
   ```

2. On the machine of the bridge, install the two packages.

   ```bash
   uv pip install --prerelease=allow wyoming-ovos-stt ovos-stt-plugin-server
   ```

   `--prerelease=allow` is necessary: the stable release of `wyoming-ovos-stt` does not give the requested language to the plugin.

3. Put the address of this server in the `mycroft.conf` of that machine.

   ```json
   {
     "stt": {
       "ovos-stt-plugin-server": {
         "urls": ["http://localhost:8080/stt"]
       }
     }
   }
   ```

4. Start the bridge.

   ```bash
   wyoming-ovos-stt --plugin-name ovos-stt-plugin-server --uri tcp://0.0.0.0:10300
   ```

5. In Home Assistant, add the Wyoming integration with the host of the bridge and port `10300`.

The bridge can also run a local STT plugin without this server.

---
[← Containers](custom-container.md) · [Home](index.md) · [Redirect a hostname →](voice-pihole.md)
