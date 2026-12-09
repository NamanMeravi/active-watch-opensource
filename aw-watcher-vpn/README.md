# aw-watcher-vpn

A single Python ActivityWatch watcher that reports VPN state locally. It uses
Windows RAS and active tunnel adapters, macOS `scutil`, and Linux NetworkManager
D-Bus. WireGuard is detected through `wg show interfaces`; OpenVPN and supported
vendor clients are detected only when an active, addressed tunnel interface is
visible. A process being present is never sufficient evidence of a connection.

## Run against the testing server

Use the existing Python 3.12 Poetry environment:

```powershell
poetry env use 3.12
poetry install
poetry run aw-watcher-vpn --testing --host 127.0.0.1 --port 5666
```

The watcher does not start `aw-server` or require `aw-qt`. Stop it with
`Ctrl+C`. `--testing` keeps its client queue/config isolated from the production
profile; the server must already be running with `aw-server --testing`.

## ActivityWatch bucket

The bucket follows the existing watcher convention:
`aw-watcher-vpn_<hostname>` (testing clients use ActivityWatch's testing client
name). Its event type is `vpnstatus`. Event data is normalized across platforms:

```json
{
  "status": "connected",
  "connection_name": "Work VPN",
  "connections": [
    {
      "name": "Work VPN",
      "client": "windows-native-vpn",
      "source": "windows-ras"
    }
  ],
  "source": "windows-ras,network-interfaces",
  "detail": ""
}
```

`status` is `connected`, `disconnected`, or `unknown`. A status heartbeat is
sent at the configured polling interval; ActivityWatch merges repeated
heartbeats and records state duration. Interface addresses, routes, DNS
settings, credentials, and traffic contents are not included.

## Detection limits

- Windows RAS identifies Windows-native VPN sessions. OpenVPN, WireGuard,
  Cisco AnyConnect and GlobalProtect are detected when their active tunnel
  adapter exposes a usable address; WireGuard also uses its `wg` interface
  query.
- macOS native VPN services are read from `scutil`. WireGuard and named tunnel
  interfaces are checked when the system exposes their state.
- Linux NetworkManager is queried over D-Bus. Outside NetworkManager, WireGuard
  uses `wg`; OpenVPN-like `tun`/`tap` interfaces require an active address and
  route.
- Missing permissions, unavailable system interfaces, and unsupported
  platforms produce `unknown`; they are not reported as disconnected. Some
  third-party clients expose no reliable state to unprivileged processes and
  will remain unknown.
