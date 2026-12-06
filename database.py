"""SQLite database initialization and data access helpers for WebWatch."""

import os
import sqlite3
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "data", "monitoring.db")


def utc_now_iso():
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection(db_path=DEFAULT_DB_PATH):
    """Open a SQLite connection with foreign keys and Row factory enabled."""
    db_dir = os.path.dirname(os.path.abspath(db_path))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path=DEFAULT_DB_PATH):
    """Initialize all required SQLite tables if they do not exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS monitors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS monitoring_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                monitor_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                http_status_code INTEGER,
                response_time REAL,
                checked_at TEXT NOT NULL,
                FOREIGN KEY (monitor_id) REFERENCES monitors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                monitor_id INTEGER NOT NULL,
                downtime_start TEXT NOT NULL,
                recovery_time TEXT,
                downtime_duration REAL,
                status TEXT NOT NULL,
                FOREIGN KEY (monitor_id) REFERENCES monitors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                monitor_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                notification_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (monitor_id) REFERENCES monitors(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_history_monitor_time
                ON monitoring_history (monitor_id, checked_at DESC, id DESC);

            CREATE INDEX IF NOT EXISTS idx_incidents_monitor_status
                ON incidents (monitor_id, status);

            CREATE INDEX IF NOT EXISTS idx_notifications_created
                ON notifications (created_at DESC, id DESC);
            """
        )
        conn.commit()


def add_monitor(db_path, name, url):
    """Insert a new website monitor and return the created row as a dict."""
    created_at = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO monitors (name, url, created_at) VALUES (?, ?, ?)",
            (name, url, created_at),
        )
        conn.commit()
        monitor_id = cursor.lastrowid
        row = conn.execute(
            "SELECT id, name, url, created_at FROM monitors WHERE id = ?",
            (monitor_id,),
        ).fetchone()
        return dict(row) if row else None


def get_all_monitors(db_path):
    """Return all registered monitors ordered by creation time."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, url, created_at FROM monitors ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_monitor_by_id(db_path, monitor_id):
    """Return a single monitor by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, url, created_at FROM monitors WHERE id = ?",
            (monitor_id,),
        ).fetchone()
        return dict(row) if row else None


def delete_monitor(db_path, monitor_id):
    """Delete a monitor and cascade its history, incidents, and notifications."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM monitors WHERE id = ?", (monitor_id,))
        conn.commit()
        return cursor.rowcount > 0


def add_history_record(
    db_path, monitor_id, status, http_status_code, response_time, checked_at
):
    """Record a single health check result in monitoring_history."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO monitoring_history
                (monitor_id, status, http_status_code, response_time, checked_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (monitor_id, status, http_status_code, response_time, checked_at),
        )
        conn.commit()
        return cursor.lastrowid


def get_latest_check(db_path, monitor_id):
    """Return the most recent monitoring_history record for a monitor."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, monitor_id, status, http_status_code, response_time, checked_at
            FROM monitoring_history
            WHERE monitor_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (monitor_id,),
        ).fetchone()
        return dict(row) if row else None


def get_monitor_history(db_path, monitor_id, limit=50):
    """Return recent monitoring history for a specific monitor."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, monitor_id, status, http_status_code, response_time, checked_at
            FROM monitoring_history
            WHERE monitor_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (monitor_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_open_incident(db_path, monitor_id):
    """Return the currently open incident for a monitor, if any."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, monitor_id, downtime_start, recovery_time, downtime_duration, status
            FROM incidents
            WHERE monitor_id = ? AND status = 'Open'
            ORDER BY id DESC
            LIMIT 1
            """,
            (monitor_id,),
        ).fetchone()
        return dict(row) if row else None


def create_incident(db_path, monitor_id, downtime_start):
    """Create a new Open incident when a website goes offline."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO incidents (monitor_id, downtime_start, recovery_time, downtime_duration, status)
            VALUES (?, ?, NULL, NULL, 'Open')
            """,
            (monitor_id, downtime_start),
        )
        conn.commit()
        return cursor.lastrowid


def resolve_incident(db_path, incident_id, recovery_time, downtime_duration):
    """Close an open incident and store recovery timestamp and observed duration."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE incidents
            SET recovery_time = ?, downtime_duration = ?, status = 'Resolved'
            WHERE id = ?
            """,
            (recovery_time, downtime_duration, incident_id),
        )
        conn.commit()


def get_all_incidents(db_path, monitor_id=None, limit=100):
    """Return incidents joined with monitor name and URL."""
    with get_connection(db_path) as conn:
        if monitor_id is not None:
            rows = conn.execute(
                """
                SELECT i.id, i.monitor_id, m.name AS monitor_name, m.url AS monitor_url,
                       i.downtime_start, i.recovery_time, i.downtime_duration, i.status
                FROM incidents i
                JOIN monitors m ON m.id = i.monitor_id
                WHERE i.monitor_id = ?
                ORDER BY i.id DESC
                LIMIT ?
                """,
                (monitor_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT i.id, i.monitor_id, m.name AS monitor_name, m.url AS monitor_url,
                       i.downtime_start, i.recovery_time, i.downtime_duration, i.status
                FROM incidents i
                JOIN monitors m ON m.id = i.monitor_id
                ORDER BY i.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def add_notification(db_path, monitor_id, message, notification_type, created_at):
    """Store a downtime, recovery, or warning notification."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO notifications (monitor_id, message, notification_type, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (monitor_id, message, notification_type, created_at),
        )
        conn.commit()
        return cursor.lastrowid


def get_all_notifications(db_path, limit=100):
    """Return notifications joined with monitor name."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT n.id, n.monitor_id, m.name AS monitor_name, m.url AS monitor_url,
                   n.message, n.notification_type, n.created_at
            FROM notifications n
            JOIN monitors m ON m.id = n.monitor_id
            ORDER BY n.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_monitors_with_stats(db_path):
    """Return all monitors enriched with latest check, uptime %, and avg response time."""
    with get_connection(db_path) as conn:
        monitors = conn.execute(
            "SELECT id, name, url, created_at FROM monitors ORDER BY id ASC"
        ).fetchall()

        results = []
        for m in monitors:
            monitor_id = m["id"]
            latest = conn.execute(
                """
                SELECT status, http_status_code, response_time, checked_at
                FROM monitoring_history
                WHERE monitor_id = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (monitor_id,),
            ).fetchone()

            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_checks,
                    SUM(CASE WHEN status IN ('Online', 'Warning') THEN 1 ELSE 0 END) AS successful_checks,
                    AVG(CASE WHEN response_time IS NOT NULL THEN response_time END) AS avg_response_time
                FROM monitoring_history
                WHERE monitor_id = ?
                """,
                (monitor_id,),
            ).fetchone()

            total_checks = agg["total_checks"] or 0
            successful_checks = agg["successful_checks"] or 0
            avg_rt = agg["avg_response_time"]

            if total_checks > 0:
                uptime_pct = round((successful_checks / total_checks) * 100, 2)
            else:
                uptime_pct = None

            results.append(
                {
                    "id": monitor_id,
                    "name": m["name"],
                    "url": m["url"],
                    "created_at": m["created_at"],
                    "current_status": latest["status"] if latest else "Not Checked",
                    "http_status_code": latest["http_status_code"] if latest else None,
                    "response_time": (
                        round(latest["response_time"], 2)
                        if latest and latest["response_time"] is not None
                        else None
                    ),
                    "average_response_time": (
                        round(avg_rt, 2) if avg_rt is not None else None
                    ),
                    "uptime_percentage": uptime_pct,
                    "last_checked_at": latest["checked_at"] if latest else None,
                    "total_checks": total_checks,
                    "successful_checks": successful_checks,
                }
            )
        return results


def get_response_time_series(db_path, limit_per_monitor=15):
    """Return recent response time points per monitor for Chart.js visualization."""
    monitors = get_all_monitors(db_path)
    series = []
    with get_connection(db_path) as conn:
        for m in monitors:
            rows = conn.execute(
                """
                SELECT status, response_time, checked_at
                FROM monitoring_history
                WHERE monitor_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (m["id"], limit_per_monitor),
            ).fetchall()
            points = [
                {
                    "checked_at": r["checked_at"],
                    "response_time": round(r["response_time"], 2)
                    if r["response_time"] is not None
                    else None,
                    "status": r["status"],
                }
                for r in reversed(rows)
            ]
            series.append(
                {
                    "monitor_id": m["id"],
                    "name": m["name"],
                    "points": points,
                }
            )
    return series


def get_dashboard_summary(db_path, monitors_with_stats=None):
    """Compute aggregate summary metrics from actual database records."""
    if monitors_with_stats is None:
        monitors_with_stats = get_monitors_with_stats(db_path)

    total_websites = len(monitors_with_stats)
    online_websites = sum(
        1 for m in monitors_with_stats if m["current_status"] == "Online"
    )
    warning_websites = sum(
        1 for m in monitors_with_stats if m["current_status"] == "Warning"
    )
    offline_websites = sum(
        1 for m in monitors_with_stats if m["current_status"] == "Offline"
    )
    not_checked_websites = sum(
        1 for m in monitors_with_stats if m["current_status"] == "Not Checked"
    )

    uptimes = [
        m["uptime_percentage"]
        for m in monitors_with_stats
        if m["uptime_percentage"] is not None
    ]
    average_uptime = round(sum(uptimes) / len(uptimes), 2) if uptimes else None

    response_times = [
        m["average_response_time"]
        for m in monitors_with_stats
        if m["average_response_time"] is not None
    ]
    average_response_time = (
        round(sum(response_times) / len(response_times), 2)
        if response_times
        else None
    )

    return {
        "total_websites": total_websites,
        "online_websites": online_websites,
        "warning_websites": warning_websites,
        "offline_websites": offline_websites,
        "not_checked_websites": not_checked_websites,
        "average_uptime": average_uptime,
        "average_response_time": average_response_time,
    }
