"""Multi-user workforce tracking for a central aw-server.

Admins register employees together with their PC's IP address. The agent on
each employee PC registers by IP, receives a client ID and device token, and
its watchers write to buckets named ``aw-watcher-<name>_<client_id>``. The
admin dashboard reads live status and time reports from those buckets.
"""

from flask import Flask

from .api import admin_bp, agent_bp, auth_bp
from .security import register_gate


def register(app: Flask) -> None:
    register_gate(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(agent_bp)
    app.register_blueprint(admin_bp)


def start_background(app: Flask) -> None:
    """Background jobs of a running server (not started in unit tests)."""
    from . import reachability

    reachability.start(app)
