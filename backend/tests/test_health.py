from config import load_settings


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_cors_allows_only_configured_origin(client):
    preflight = {"Access-Control-Request-Method": "POST"}
    ok = client.options("/match", headers={"Origin": "http://localhost:3000", **preflight})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = client.options("/match", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in bad.headers


def test_load_settings_reads_env():
    s = load_settings({"ALLOWED_ORIGINS": "https://a.example, https://b.example",
                       "MAX_SONGS": "5", "ADMIN_PASSWORD": ""})
    assert s.allowed_origins == ("https://a.example", "https://b.example")
    assert s.max_songs == 5 and s.admin_password is None
