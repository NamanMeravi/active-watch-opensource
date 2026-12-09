aw-server
============

[![Build Status](https://github.com/ActivityWatch/aw-server/workflows/Build/badge.svg?branch=master)](https://github.com/ActivityWatch/aw-server/actions?query=workflow%3ABuild+branch%3Amaster)
[![Coverage Status](https://codecov.io/gh/ActivityWatch/aw-server/branch/master/graph/badge.svg)](https://codecov.io/gh/ActivityWatch/aw-server)


ActivityWatch server, for secure storage and retrieval of all your Quantified Self data.

**Note:** In the future this will no longer be the default server used by ActivityWatch, instead we will be using [aw-server-rust](https://github.com/ActivityWatch/aw-server-rust/). The fate of this repo is uncertain, but it will likely be around and maintained for a while (as a reference implementation, for prototyping, etc).


## Build and Install

To install program and dependencies, Poetry is required. You'll want to activate a `venv` before building.

```bash
make build
```

The `aw-server` binary should now be available to you in your PATH (if it is set correctly).

## Usage

Run aw-server:

```bash
aw-server
```

To bind explicitly to IPv6 loopback, run `aw-server --host ::1` and open
`http://[::1]:5600`. The default `localhost` binding depends on your system's
address resolution and may listen only on IPv4.

## Development

If you want to run aw-server in development, you probably want to run a
development instance beside your personal (stable) instance. You can do
this by giving aw-server the `--testing` flag. This will start the server
on another port and use a separate datastore.

```bash
aw-server --testing
```

### Multi-user workforce server

This aw-server can run centrally for many employee PCs (Windows). Admins and
employee records live in MongoDB (`AW_EMPLOYEE_MONGODB_URI` in `.env`, which
is git-ignored); watcher events stay in aw-server's own datastore, in buckets
named `aw-watcher-<name>_<client_id>`.

```powershell
# on the server PC (listen on the office network)
poetry run aw-server --host 0.0.0.0 --port 5600
```

1. On the server PC, create the first admin (only allowed from the server PC itself):
   `POST /api/0/auth/setup {"name", "username", "password"}`.
2. Admins/registrars add employees with their PC's fixed IP:
   `POST /api/0/workforce/employees {"id": "EMP-1023", "name", "department", "pc_ip"}`.
3. On each employee PC: `aw-agent run --server http://<server-ip>:5600`
   (see `aw-agent/README.md`). The server matches the PC by IP and returns a
   client ID and device token. Devices can only write to their own buckets.
4. Dashboard endpoints (send `X-AW-Session`): `/api/0/workforce/live`,
   `/api/0/workforce/report?start=&end=`,
   `/api/0/workforce/employees/<id>/report`, `/alerts`, `/devices`, `/audit`.

Do not set `[server.auth] api_key` on the central server: devices authenticate
with their own tokens. For a local demo without MongoDB, start the server with
`AW_WORKFORCE_DB=memory` (nothing is kept after a restart).

## API Examples

You can also get a very decent API browser by browsing to `localhost:5600` after starting the server.

There are also some API examples in the [documentation](https://docs.activitywatch.net/en/latest/api.html).

