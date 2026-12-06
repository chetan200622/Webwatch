"""Flask application and REST API for WebWatch Website Uptime Monitoring."""

import os
import sqlite3
import sys

from flask import Flask, jsonify, render_template, request

from database import (
    DEFAULT_DB_PATH,
    add_monitor,
    delete_monitor,
    get_all_incidents,
    get_all_notifications,
    get_connection,
    get_dashboard_summary,
    get_monitor_by_id,
    get_monitor_history,
    get_monitors_with_stats,
    get_response_time_series,
    init_db,
)
from monitor import check_all_monitors, check_monitor, validate_url
from scheduler import is_scheduler_running, start_scheduler


def create_app(test_config=None):
    """Create and configure the Flask application."""
    flask_app = Flask(__name__)
    flask_app.config["DATABASE"] = os.environ.get(
        "WEBMONITOR_DB_PATH", DEFAULT_DB_PATH
    )
    flask_app.config["TESTING"] = False

    if test_config:
        flask_app.config.update(test_config)

    db_path = flask_app.config["DATABASE"]
    init_db(db_path)

    should_start_scheduler = (
        not flask_app.config.get("TESTING", False)
        and os.environ.get("DISABLE_SCHEDULER") != "1"
        and (
            not flask_app.debug
            or os.environ.get("WERKZEUG_RUN_MAIN") == "true"
        )
    )
    if should_start_scheduler:
        start_scheduler(db_path)

    @flask_app.route("/")
    def index():
        """Serve the WebWatch monitoring dashboard."""
        return render_template("index.html")

    @flask_app.route("/health", methods=["GET"])
    def health():
        """Application health endpoint for CI/CD verification."""
        try:
            with get_connection(flask_app.config["DATABASE"]) as conn:
                conn.execute("SELECT 1").fetchone()
            return (
                jsonify(
                    {
                        "status": "healthy",
                        "database": "connected",
                        "scheduler_running": is_scheduler_running(),
                    }
                ),
                200,
            )
        except Exception as exc:
            return jsonify({"status": "unhealthy", "error": str(exc)}), 500

    @flask_app.route("/api/dashboard", methods=["GET"])
    def api_dashboard():
        """Return complete live monitoring data for the dashboard."""
        current_db = flask_app.config["DATABASE"]
        monitors = get_monitors_with_stats(current_db)
        summary = get_dashboard_summary(current_db, monitors)
        summary["scheduler_running"] = is_scheduler_running()
        response_history = get_response_time_series(current_db, limit_per_monitor=15)
        incidents = get_all_incidents(current_db, limit=100)
        notifications = get_all_notifications(current_db, limit=100)

        return (
            jsonify(
                {
                    "summary": summary,
                    "monitors": monitors,
                    "response_history": response_history,
                    "incidents": incidents,
                    "notifications": notifications,
                }
            ),
            200,
        )

    @flask_app.route("/api/monitors", methods=["GET"])
    def api_list_monitors():
        """Return all registered monitors with computed stats."""
        monitors = get_monitors_with_stats(flask_app.config["DATABASE"])
        return jsonify({"monitors": monitors}), 200

    @flask_app.route("/api/monitors", methods=["POST"])
    def api_add_monitor():
        """Validate, register, and immediately check a new website monitor."""
        payload = request.get_json(silent=True) or {}
        name = (payload.get("name") or "").strip()
        url = (payload.get("url") or "").strip()

        if not name:
            return jsonify({"error": "Website name is required."}), 400
        if len(name) > 100:
            return (
                jsonify({"error": "Website name must be 100 characters or fewer."}),
                400,
            )

        is_valid, validation_result = validate_url(url)
        if not is_valid:
            return jsonify({"error": validation_result}), 400

        current_db = flask_app.config["DATABASE"]
        try:
            monitor = add_monitor(current_db, name, validation_result)
        except sqlite3.IntegrityError:
            return (
                jsonify({"error": "This website URL is already being monitored."}),
                409,
            )

        initial_check = check_monitor(current_db, monitor["id"])
        updated_monitors = get_monitors_with_stats(current_db)
        monitor_stats = next(
            (m for m in updated_monitors if m["id"] == monitor["id"]), monitor
        )

        return (
            jsonify(
                {
                    "message": "Website added and initial health check completed.",
                    "monitor": monitor_stats,
                    "initial_check": initial_check,
                }
            ),
            201,
        )

    @flask_app.route("/api/monitors/<int:monitor_id>", methods=["DELETE"])
    def api_delete_monitor(monitor_id):
        """Remove a website monitor from the system."""
        deleted = delete_monitor(flask_app.config["DATABASE"], monitor_id)
        if not deleted:
            return jsonify({"error": "Website monitor not found."}), 404
        return jsonify({"message": "Website monitor removed."}), 200

    @flask_app.route("/api/monitors/<int:monitor_id>/check", methods=["POST"])
    def api_check_monitor_now(monitor_id):
        """Manually trigger an immediate health check for a single website."""
        current_db = flask_app.config["DATABASE"]
        result = check_monitor(current_db, monitor_id)
        if result is None:
            return jsonify({"error": "Website monitor not found."}), 404

        updated_monitors = get_monitors_with_stats(current_db)
        monitor_stats = next(
            (m for m in updated_monitors if m["id"] == monitor_id), None
        )
        return jsonify({"check": result, "monitor": monitor_stats}), 200

    @flask_app.route("/api/monitors/check-all", methods=["POST"])
    def api_check_all_monitors():
        """Manually trigger health checks for all registered websites."""
        results = check_all_monitors(flask_app.config["DATABASE"])
        return jsonify({"checked": len(results), "results": results}), 200

    @flask_app.route("/api/monitors/<int:monitor_id>/history", methods=["GET"])
    def api_monitor_history(monitor_id):
        """Return individual website monitoring history and incidents."""
        current_db = flask_app.config["DATABASE"]
        monitor = get_monitor_by_id(current_db, monitor_id)
        if not monitor:
            return jsonify({"error": "Website monitor not found."}), 404

        all_stats = get_monitors_with_stats(current_db)
        monitor_stats = next(
            (m for m in all_stats if m["id"] == monitor_id), monitor
        )
        history = get_monitor_history(current_db, monitor_id, limit=50)
        incidents = get_all_incidents(current_db, monitor_id=monitor_id, limit=50)

        return (
            jsonify(
                {
                    "monitor": monitor_stats,
                    "history": history,
                    "incidents": incidents,
                }
            ),
            200,
        )

    @flask_app.route("/api/incidents", methods=["GET"])
    def api_incidents():
        """Return all recorded downtime and recovery incidents."""
        incidents = get_all_incidents(flask_app.config["DATABASE"], limit=100)
        return jsonify({"incidents": incidents}), 200

    @flask_app.route("/api/notifications", methods=["GET"])
    def api_notifications():
        """Return recent downtime and recovery notifications."""
        notifications = get_all_notifications(flask_app.config["DATABASE"], limit=100)
        return jsonify({"notifications": notifications}), 200

    return flask_app


if "pytest" not in sys.modules and not os.environ.get("PYTEST_CURRENT_TEST"):
    app = create_app()
else:
    app = None


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
