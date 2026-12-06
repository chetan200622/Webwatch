"""Website health checking, URL validation, and incident detection for WebWatch."""

import ipaddress
import socket
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests

from database import (
    add_history_record,
    add_notification,
    create_incident,
    get_all_monitors,
    get_latest_check,
    get_monitor_by_id,
    get_open_incident,
    resolve_incident,
    utc_now_iso,
)

REQUEST_TIMEOUT_SECONDS = 5
SLOW_RESPONSE_THRESHOLD_MS = 2000.0
MAX_REDIRECTS = 5

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
}


def _is_public_ip(ip_obj):
    """Return True only if an IP address is publicly routable."""
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def validate_url(url):
    """
    Validate that a URL is a public HTTP or HTTPS URL.

    Blocks localhost, private network addresses, link-local, loopback,
    reserved IPs, and non-HTTP/HTTPS schemes.
    Returns (is_valid, result_or_error_message).
    """
    if not isinstance(url, str):
        return False, "URL must be a text string."

    cleaned = url.strip()
    if not cleaned:
        return False, "Website URL is required."

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed."

    if not parsed.netloc or not parsed.hostname:
        return False, "Please enter a valid website URL with a domain name."

    if parsed.username or parsed.password:
        return False, "URLs containing embedded credentials are not allowed."

    hostname = parsed.hostname.strip(".").lower()
    if (
        hostname in BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        return False, "Localhost and internal network addresses are not allowed."

    # Check if hostname is an IP literal
    try:
        ip_obj = ipaddress.ip_address(hostname)
        if not _is_public_ip(ip_obj):
            return False, "Private, loopback, or reserved IP addresses are not allowed."
        return True, cleaned
    except ValueError:
        pass

    # If hostname has no dot (single-label internal hostname), block it
    if "." not in hostname:
        return False, "Please enter a valid public domain name."

    # Check resolved DNS addresses if DNS resolution is available
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for info in addr_info:
            resolved_ip = info[4][0].split("%")[0]
            ip_obj = ipaddress.ip_address(resolved_ip)
            if not _is_public_ip(ip_obj):
                return (
                    False,
                    "Domain resolves to a private or internal network address.",
                )
    except socket.gaierror:
        # Allow syntactically valid public domains when offline / DNS unavailable
        pass

    return True, cleaned


def perform_http_check(url, timeout=REQUEST_TIMEOUT_SECONDS):
    """
    Perform an HTTP GET request to the target URL, following public redirects safely.

    Returns a dictionary containing:
      status ('Online', 'Warning', 'Offline'),
      http_status_code (int or None),
      response_time (float ms or None),
      reason (str)
    """
    current_url = url
    start_time = time.perf_counter()

    try:
        response = None
        for _ in range(MAX_REDIRECTS + 1):
            response = requests.get(
                current_url,
                timeout=timeout,
                allow_redirects=False,
                headers={"User-Agent": "WebWatch-Monitor/1.0"},
            )

            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    break
                next_url = urljoin(current_url, location)
                is_valid, validation_msg = validate_url(next_url)
                if not is_valid:
                    return {
                        "status": "Offline",
                        "http_status_code": None,
                        "response_time": None,
                        "reason": f"Blocked redirect: {validation_msg}",
                    }
                current_url = next_url
                continue
            break
        else:
            return {
                "status": "Offline",
                "http_status_code": None,
                "response_time": None,
                "reason": "Too many redirects",
            }

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        status_code = response.status_code

        if 200 <= status_code < 300:
            if elapsed_ms >= SLOW_RESPONSE_THRESHOLD_MS:
                return {
                    "status": "Warning",
                    "http_status_code": status_code,
                    "response_time": elapsed_ms,
                    "reason": f"Slow response ({elapsed_ms} ms)",
                }
            return {
                "status": "Online",
                "http_status_code": status_code,
                "response_time": elapsed_ms,
                "reason": f"HTTP {status_code}",
            }

        if 300 <= status_code < 400:
            return {
                "status": "Warning",
                "http_status_code": status_code,
                "response_time": elapsed_ms,
                "reason": f"HTTP {status_code} redirect",
            }

        return {
            "status": "Offline",
            "http_status_code": status_code,
            "response_time": elapsed_ms,
            "reason": f"HTTP {status_code}",
        }

    except requests.Timeout:
        return {
            "status": "Offline",
            "http_status_code": None,
            "response_time": None,
            "reason": f"Request timed out after {timeout}s",
        }
    except requests.ConnectionError:
        return {
            "status": "Offline",
            "http_status_code": None,
            "response_time": None,
            "reason": "Connection failed",
        }
    except requests.RequestException as exc:
        return {
            "status": "Offline",
            "http_status_code": None,
            "response_time": None,
            "reason": f"Request error: {exc}",
        }


def _compute_duration_seconds(start_iso, end_iso):
    """Calculate elapsed seconds between two UTC ISO timestamps."""
    start_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
    return max(0.0, round((end_dt - start_dt).total_seconds(), 2))


def check_monitor(db_path, monitor_id):
    """
    Execute a health check for one monitor, persist history, manage incidents,
    and generate non-duplicate downtime/recovery notifications.
    """
    monitor = get_monitor_by_id(db_path, monitor_id)
    if not monitor:
        return None

    prev_check = get_latest_check(db_path, monitor_id)
    prev_status = prev_check["status"] if prev_check else None
    open_incident = get_open_incident(db_path, monitor_id)

    result = perform_http_check(monitor["url"])
    checked_at = utc_now_iso()
    status = result["status"]
    http_code = result["http_status_code"]
    response_time = result["response_time"]
    reason = result["reason"]

    add_history_record(
        db_path=db_path,
        monitor_id=monitor_id,
        status=status,
        http_status_code=http_code,
        response_time=response_time,
        checked_at=checked_at,
    )

    if status == "Offline":
        if open_incident is None:
            create_incident(db_path, monitor_id, checked_at)

        # Prevent duplicate downtime notification if already Offline
        if prev_status != "Offline":
            add_notification(
                db_path=db_path,
                monitor_id=monitor_id,
                message=f"{monitor['name']} is Offline ({reason})",
                notification_type="downtime",
                created_at=checked_at,
            )
    else:
        if open_incident is not None:
            duration_seconds = _compute_duration_seconds(
                open_incident["downtime_start"], checked_at
            )
            resolve_incident(
                db_path=db_path,
                incident_id=open_incident["id"],
                recovery_time=checked_at,
                downtime_duration=duration_seconds,
            )

        if prev_status == "Offline":
            add_notification(
                db_path=db_path,
                monitor_id=monitor_id,
                message=f"{monitor['name']} is back {status} ({reason})",
                notification_type="recovery",
                created_at=checked_at,
            )
        elif status == "Warning" and prev_status != "Warning":
            add_notification(
                db_path=db_path,
                monitor_id=monitor_id,
                message=f"{monitor['name']} warning: {reason}",
                notification_type="warning",
                created_at=checked_at,
            )

    return {
        "monitor_id": monitor_id,
        "name": monitor["name"],
        "url": monitor["url"],
        "status": status,
        "http_status_code": http_code,
        "response_time": response_time,
        "reason": reason,
        "checked_at": checked_at,
    }


def check_all_monitors(db_path):
    """Run health checks for every registered monitor in the database."""
    monitors = get_all_monitors(db_path)
    results = []
    for monitor in monitors:
        res = check_monitor(db_path, monitor["id"])
        if res:
            results.append(res)
    return results
