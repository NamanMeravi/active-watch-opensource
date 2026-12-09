import pytest

from awcommon import agent, agent_config, client, identity
from awcommon.agent_config import AgentConfig


@pytest.fixture(autouse=True)
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AW_AGENT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("AW_AGENT_DISABLE", raising=False)
    return tmp_path


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, json, timeout):
        self.calls.append((url, json))
        return self.response


def test_config_round_trip_escapes_values(config_dir):
    cfg = AgentConfig(server="http://10.0.0.1:5600", client_id="abc", token='t"o\\k',
                      employee_id="EMP-1", employee_name="Ravi")
    agent_config.save(cfg)
    loaded = agent_config.load()
    assert loaded == cfg
    assert loaded.registered


def test_register_sends_identity_and_saves_token(monkeypatch):
    monkeypatch.setattr(identity, "machine_guid", lambda: "guid-1234-5678")
    monkeypatch.setattr(identity, "hostname", lambda: "SALES-PC-07")
    monkeypatch.setattr(identity, "local_ips", lambda server: ["192.168.1.23"])
    monkeypatch.setattr(identity, "windows_user", lambda: "ravi")
    session = FakeSession(FakeResponse(200, {
        "client_id": "c1d2", "token": "secret", "status": "active",
        "employee": {"id": "EMP-1023", "name": "Ravi Kumar"}}))

    cfg = agent.register("http://192.168.1.10:5600/", session=session)

    url, payload = session.calls[0]
    assert url == "http://192.168.1.10:5600/api/0/agent/register"
    assert payload == {"machine_guid": "guid-1234-5678", "hostname": "SALES-PC-07",
                       "local_ips": ["192.168.1.23"], "windows_user": "ravi"}
    assert cfg.employee_id == "EMP-1023"
    assert agent_config.load().token == "secret"


def test_register_rejected_shows_server_message(monkeypatch):
    monkeypatch.setattr(identity, "local_ips", lambda server: [])
    session = FakeSession(FakeResponse(403, {"error": "This PC (1.2.3.4) is not registered."}))
    with pytest.raises(agent.RegistrationError, match="not registered"):
        agent.register("http://x:5600", session=session)
    assert agent_config.load() is None


def test_make_client_uses_agent_identity():
    agent_config.save(AgentConfig(server="http://192.168.1.10:5600", client_id="c1d2",
                                  token="secret", employee_id="EMP-1023"))
    c = client.make_client("aw-watcher-test-a", testing=True)
    assert c.server_address == "http://192.168.1.10:5600"
    assert c.client_hostname == "c1d2"
    assert c._headers()["Authorization"] == "Bearer secret"
    assert f"{c.client_name}_{c.client_hostname}" == "aw-watcher-test-a_c1d2"


def test_make_client_without_registration_is_local(monkeypatch):
    c = client.make_client("aw-watcher-test-b", testing=True)
    assert c.client_hostname == identity.hostname()
    assert "Authorization" not in c._headers()


def test_outbound_ip_for_loopback_server():
    assert identity.outbound_ip("http://127.0.0.1:5600") == "127.0.0.1"
