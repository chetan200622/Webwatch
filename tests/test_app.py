"""Automated Pytest test suite for WebWatch (offline-safe with mocked HTTP)."""

import os
import sys
from unittest.mock import MagicMock

import pytest
import requests

# Ensure project root is on sys.path when pytest runs from any directory
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import monitor  # noqa: E402
from app import create_app  # noqa: E402
from database import (  # noqa: E402
    add_monitor,
    get_all_incidents,
    get_all_notifications,
    get_monitor_history,
    get_monitors_with_stats,
)
from scheduler import is_scheduler_running  # noqa: E402


def _mock_response(status_code=200, headers=None):
    """Create a lightweight mock requests.Response object."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = headers or {}
    return resp


@pytest.fixture
def client(tmp_path):
    """Create a Flask test client backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_monitoring.db"
    app = create_app({"TESTING": True, "DATABASE": str(db_file)})
    with app.test_client() as test_client:
        yield test_client, str(db_file)


def test_app_startup_and_health_endpoint(client):
    """Verify the app starts, serves the dashboard, and reports healthy with scheduler off."""
    test_client, _ = client

    assert is_scheduler_running() is False

    health_resp = test_client.get("/health")
    assert health_resp.status_code == 200
    data = health_resp.get_json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["scheduler_running"] is False

    home_resp = test_client.get("/")
    assert home_resp.status_code == 200
    assert b"WebWatch" in home_resp.data


def test_website_url_validation(monkeypatch):
    """Verify public HTTP/HTTPS URLs pass while localhost, private IPs, and bad schemes fail."""
    # Mock DNS resolution to avoid network dependency
    monkeypatch.setattr(
        monitor.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    assert monitor.validate_url("https://example.com")[0] is True
    assert monitor.validate_url("http://example.org/status")[0] is True

    assert monitor.validate_url("")[0] is False
    assert monitor.validate_url("ftp://example.com")[0] is False
    assert monitor.validate_url("http://localhost:5000")[0] is False
    assert monitor.validate_url("http://127.0.0.1:8080")[0] is False
    assert monitor.validate_url("http://192.168.1.1")[0] is False
    assert monitor.validate_url("http://10.0.0.5")[0] is False
    assert monitor.validate_url("http://169.254.169.254/latest/meta-data")[0] is False


def test_redirect_to_internal_destination_blocked(monkeypatch):
    """Verify redirects to localhost or private IPs are blocked."""
    monkeypatch.setattr(
        monitor.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    redirect_resp = _mock_response(
        status_code=302, headers={"Location": "http://127.0.0.1:5000/admin"}
    )
    monkeypatch.setattr(monitor.requests, "get", lambda *args, **kwargs: redirect_resp)

    result = monitor.perform_http_check("https://example.com")
    assert result["status"] == "Offline"
    assert "Blocked redirect" in result["reason"]


def test_add_and_remove_website(client, monkeypatch):
    """Verify adding a website triggers an initial check and removing deletes it."""
    test_client, _ = client
    monkeypatch.setattr(
        monitor.socket,
        "getaddrinfo",
        lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    monkeypatch.setattr(
        monitor.requests,
        "get",
        lambda *args, **kwargs: _mock_response(200),
    )

    # Add valid website
    add_resp = test_client.post(
        "/api/monitors",
        json={"name": "Example Site", "url": "https://example.com"},
    )
    assert add_resp.status_code == 201
    created = add_resp.get_json()
    monitor_id = created["monitor"]["id"]
    assert created["monitor"]["name"] == "Example Site"
    assert created["monitor"]["current_status"] == "Online"
    assert created["monitor"]["http_status_code"] == 200

    # Reject duplicate URL
    dup_resp = test_client.post(
        "/api/monitors",
        json={"name": "Example Duplicate", "url": "https://example.com"},
    )
    assert dup_resp.status_code == 409

    # Reject localhost URL
    bad_resp = test_client.post(
        "/api/monitors",
        json={"name": "Local", "url": "http://localhost:5000"},
    )
    assert bad_resp.status_code == 400

    # Remove website
    del_resp = test_client.delete(f"/api/monitors/{monitor_id}")
    assert del_resp.status_code == 200

    # Confirm removed
    list_resp = test_client.get("/api/monitors")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["monitors"] == []


def test_successful_website_health_check(client, monkeypatch):
    """Verify an HTTP 200 response marks the monitor Online and stores history."""
    test_client, db_path = client
    m = add_monitor(db_path, "Healthy Site", "https://example.com")

    # Before any check, status should be "Not Checked"
    stats_before = get_monitors_with_stats(db_path)
    assert stats_before[0]["current_status"] == "Not Checked"
    assert stats_before[0]["uptime_percentage"] is None

    monkeypatch.setattr(
        monitor.requests,
        "get",
        lambda *args, **kwargs: _mock_response(200),
    )

    resp = test_client.post(f"/api/monitors/{m['id']}/check")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["check"]["status"] == "Online"
    assert payload["check"]["http_status_code"] == 200
    assert payload["check"]["response_time"] is not None
    assert payload["monitor"]["uptime_percentage"] == 100.0

    history = get_monitor_history(db_path, m["id"])
    assert len(history) == 1
    assert history[0]["status"] == "Online"


def test_failed_website_health_check(client, monkeypatch):
    """Verify HTTP 500, 404, timeouts, and connection errors mark the monitor Offline."""
    test_client, db_path = client
    m = add_monitor(db_path, "Failing Site", "https://example.com")

    # 1. HTTP 500
    monkeypatch.setattr(
        monitor.requests,
        "get",
        lambda *args, **kwargs: _mock_response(500),
    )
    r1 = test_client.post(f"/api/monitors/{m['id']}/check").get_json()
    assert r1["check"]["status"] == "Offline"
    assert r1["check"]["http_status_code"] == 500

    # 2. HTTP 404
    monkeypatch.setattr(
        monitor.requests,
        "get",
        lambda *args, **kwargs: _mock_response(404),
    )
    r2 = test_client.post(f"/api/monitors/{m['id']}/check").get_json()
    assert r2["check"]["status"] == "Offline"
    assert r2["check"]["http_status_code"] == 404

    # 3. Request timeout
    def raise_timeout(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(monitor.requests, "get", raise_timeout)
    r3 = test_client.post(f"/api/monitors/{m['id']}/check").get_json()
    assert r3["check"]["status"] == "Offline"
    assert r3["check"]["http_status_code"] is None

    # 4. Connection error
    def raise_conn_error(*args, **kwargs):
        raise requests.ConnectionError("unreachable")

    monkeypatch.setattr(monitor.requests, "get", raise_conn_error)
    r4 = test_client.post(f"/api/monitors/{m['id']}/check").get_json()
    assert r4["check"]["status"] == "Offline"
    assert r4["monitor"]["uptime_percentage"] == 0.0


def test_uptime_percentage_calculation(client, monkeypatch):
    """Verify observed uptime percentage matches (Successful / Total) * 100."""
    test_client, db_path = client
    m = add_monitor(db_path, "Uptime Test", "https://example.com")

    responses = iter(
        [
            _mock_response(200),
            _mock_response(200),
            _mock_response(503),
        ]
    )
    monkeypatch.setattr(monitor.requests, "get", lambda *args, **kwargs: next(responses))

    for _ in range(3):
        test_client.post(f"/api/monitors/{m['id']}/check")

    stats = get_monitors_with_stats(db_path)[0]
    assert stats["total_checks"] == 3
    assert stats["successful_checks"] == 2
    assert stats["uptime_percentage"] == 66.67


def test_downtime_and_recovery_detection(client, monkeypatch):
    """Verify incident opening/closing and non-duplicate notifications on transitions."""
    test_client, db_path = client
    m = add_monitor(db_path, "Transition Site", "https://example.com")

    # Sequence: Online -> Offline -> Offline (no dup) -> Online (recovery) -> Online (no dup)
    responses = iter(
        [
            _mock_response(200),
            _mock_response(500),
            _mock_response(500),
            _mock_response(200),
            _mock_response(200),
        ]
    )
    monkeypatch.setattr(monitor.requests, "get", lambda *args, **kwargs: next(responses))

    # 1. Online (initial healthy check -> 0 incidents, 0 notifications)
    test_client.post(f"/api/monitors/{m['id']}/check")
    assert len(get_all_incidents(db_path)) == 0
    assert len(get_all_notifications(db_path)) == 0

    # 2. Offline -> opens 1 incident, creates 1 downtime notification
    test_client.post(f"/api/monitors/{m['id']}/check")
    incidents = get_all_incidents(db_path)
    notifications = get_all_notifications(db_path)
    assert len(incidents) == 1
    assert incidents[0]["status"] == "Open"
    assert len(notifications) == 1
    assert notifications[0]["notification_type"] == "downtime"

    # 3. Still Offline -> keeps same incident open, does NOT create duplicate notification
    test_client.post(f"/api/monitors/{m['id']}/check")
    assert len(get_all_incidents(db_path)) == 1
    assert len(get_all_notifications(db_path)) == 1

    # 4. Recovered to Online -> resolves incident, creates 1 recovery notification
    test_client.post(f"/api/monitors/{m['id']}/check")
    incidents = get_all_incidents(db_path)
    notifications = get_all_notifications(db_path)
    assert len(incidents) == 1
    assert incidents[0]["status"] == "Resolved"
    assert incidents[0]["recovery_time"] is not None
    assert incidents[0]["downtime_duration"] is not None
    assert len(notifications) == 2
    assert notifications[0]["notification_type"] == "recovery"

    # 5. Still Online -> no duplicate recovery notification
    test_client.post(f"/api/monitors/{m['id']}/check")
    assert len(get_all_notifications(db_path)) == 2
