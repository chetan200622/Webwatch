# WebWatch – Website Uptime Monitoring System Using DevOps and CI/CD

WebWatch is a lightweight, full-stack website uptime monitoring web application built with **Python Flask**, **SQLite**, **APScheduler**, **Chart.js**, and **Lucide Icons**, integrated with a complete **Git, GitHub, Jenkins, and Docker** CI/CD pipeline.

---

## Six Core Application Features

1. **Multiple Website Monitoring**
   - Register websites by name and public HTTP/HTTPS URL.
   - View all registered monitors on a single SaaS-style dashboard.
   - Trigger manual **"Check Now"** or **"Check All Now"** health checks.
   - Remove websites from monitoring cleanly.

2. **Automatic Health Checks**
   - Background `APScheduler` job automatically checks every registered website every **60 seconds**.
   - Classifies monitors as **Online**, **Warning** (slow 2xx response >= 2000 ms), or **Offline** (4xx/5xx, timeout, connection error, or blocked internal redirect).
   - Displays HTTP status codes (e.g. `200`, `404`, `500`) and handles 5-second request timeouts and connection errors safely.
   - Blocks `localhost`, private network IPs, and redirects to internal destinations.

3. **Response Time Analysis**
   - Measures response latency in milliseconds (`ms`).
   - Displays latest and average response times per website and across the dashboard.
   - Visualizes response time trends using interactive **Chart.js** line charts.

4. **Uptime and Downtime Analytics**
   - Computes observed uptime using:
     `Uptime (%) = (Successful Checks / Total Checks) × 100`
   - Displays `"Not Checked"` when a website has no monitoring records yet.
   - Summarizes Total, Online, and Offline website counts and availability breakdown doughnut charts.

5. **Downtime and Recovery Alerts**
   - Generates **downtime** notifications when a website transitions to `Offline`.
   - Generates **recovery** notifications when a website comes back `Online`/`Warning`.
   - Prevents duplicate notifications when status remains unchanged.

6. **Monitoring History and Incident Logs**
   - Persists all check results, incidents, and notifications in **SQLite** (`data/monitoring.db`).
   - Records incident `downtime_start`, `recovery_time`, and observed `downtime_duration`.
   - Allows inspecting individual website check history, latency chart, and incidents from the dashboard.

---

## Technologies Used

| Component          | Technology            |
| ------------------ | --------------------- |
| Frontend           | HTML, CSS, JavaScript |
| Backend            | Python Flask          |
| Database           | SQLite                |
| Website Monitoring | Python Requests       |
| Task Scheduling    | APScheduler           |
| Charts             | Chart.js              |
| Icons              | Lucide Icons          |
| Version Control    | Git & GitHub          |
| CI/CD Pipeline     | Jenkins               |
| Containerization   | Docker                |
| Automated Testing  | Pytest                |
| Environment        | Linux / Ubuntu / WSL2 |

---

## System Architecture

```text
WebWatch Dashboard (HTML / CSS / JS / Chart.js / Lucide)
        ↕  Fetch API (every 10s + user actions)
Python Flask REST API (app.py)
        ↕
Monitoring Engine (monitor.py) + APScheduler (scheduler.py, every 60s)
        ↕
SQLite Database (database.py -> data/monitoring.db)

DevOps Pipeline:
Source Code -> Git & GitHub -> Jenkins (Checkout -> Install -> Pytest -> Docker Build -> Deploy -> Health Check) -> http://localhost:5000
```

---

## Application Workflow

1. User clicks **Add Website** and submits a website name and public URL.
2. Flask validates the URL (blocking localhost/private networks) and saves the monitor in SQLite.
3. The monitoring engine immediately runs an initial HTTP health check and records the result.
4. APScheduler checks all registered monitors automatically every 60 seconds.
5. The dashboard polls `/api/dashboard` every 10 seconds to update cards, charts, tables, incidents, and notifications without reloading the page.
6. When a monitor goes `Offline`, an `Open` incident and a downtime notification are created (without duplicating alerts on repeated failures).
7. When the monitor recovers, the open incident is marked `Resolved` with its observed downtime duration, and a recovery notification is created.

---

## Project Folder Structure

```text
webwatch/
├── app.py
├── monitor.py
├── database.py
├── scheduler.py
├── requirements.txt
├── Dockerfile
├── Jenkinsfile
├── .gitignore
├── .dockerignore
├── README.md
├── templates/
│   └── index.html
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── script.js
├── tests/
│   └── test_app.py
└── data/
    └── monitoring.db
```

---

## Local Installation & Execution (Linux / Ubuntu / WSL2)

```bash
# 1. Navigate to the project folder
cd webwatch

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the Flask application
python3 app.py
```

Open **http://localhost:5000** in your browser.

*(On Windows PowerShell, activate the venv with `.\venv\Scripts\Activate.ps1` and run `python app.py`.)*

### Linux File Management & Verification Commands

```bash
ls -la
mkdir -p data
chmod 755 app.py
curl -f http://localhost:5000/health
```

---

## Automated Testing (Pytest)

All HTTP calls are mocked and a temporary SQLite database is used with the scheduler disabled:

```bash
pytest -v
```

---

## Git & GitHub Setup Commands

```bash
# Initialize repository and commit project
git init
git add .
git commit -m "Initial commit: WebWatch monitoring application and CI/CD pipeline"

# Connect to GitHub and push main branch
git branch -M main
git remote add origin https://github.com/chetan200622/Webwatch.git
git push -u origin main

# Demonstrate Git branching and merging
git checkout -b feature/ui-improvements
# (make and test changes)
git add .
git commit -m "Improve monitoring dashboard UI"
git checkout main
git merge feature/ui-improvements
git push origin main

# Pull latest changes
git pull origin main
```

---

## Docker Build & Run Commands

```bash
# Build the Docker image
docker build -t webwatch:latest .

# Create a persistent Docker volume for SQLite
docker volume create webwatch_data

# Run the container on port 5000
docker run -d \
  --name webwatch \
  --restart unless-stopped \
  -p 5000:5000 \
  -v webwatch_data:/app/data \
  webwatch:latest

# Verify container health
curl -f http://localhost:5000/health
```

Database persistence test: stop and remove the container (`docker rm -f webwatch`), start a new container with `-v webwatch_data:/app/data`, and your monitored websites and history remain intact.

---

## Jenkins Configuration Steps

1. Install **Jenkins** (with **Git** and **Pipeline** plugins) and ensure the `jenkins` user has permission to run `docker` (`sudo usermod -aG docker jenkins` and restart Jenkins).
2. Open Jenkins (`http://localhost:8080`) → **New Item** → select **Pipeline** → name it `WebWatch-CICD`.
3. Under **Build Triggers**, select **Poll SCM** (e.g. `H/5 * * * *`) or trigger manually using **Build Now**.
4. Under **Pipeline**:
   - **Definition**: `Pipeline script from SCM`
   - **SCM**: `Git`
   - **Repository URL**: `https://github.com/chetan200622/Webwatch.git`
   - **Branch Specifier**: `*/main`
   - **Script Path**: `Jenkinsfile`
5. Save and click **Build Now**.
6. Jenkins executes all 6 stages:
   1. Checkout Source Code
   2. Install Dependencies
   3. Run Automated Tests (`pytest -v` — halts pipeline on failure)
   4. Build Docker Image
   5. Deploy Docker Container
   6. Verify Application Health (`curl -f http://localhost:5000/health`)

---

## Project Demonstration Procedure

1. **Show Running CI/CD Pipeline**: Trigger the Jenkins pipeline (or run `pytest -v` + `docker build` + `docker run`), confirming all 6 stages succeed and `/health` returns `{"status": "healthy"}`.
2. **Add Websites**: Open `http://localhost:5000`, click **Add Website**, and register public sites (e.g., `https://example.com`, `https://httpbin.org/status/200`).
3. **Demonstrate Validation**: Try adding `http://localhost:5000` or `http://192.168.1.1` to show SSRF/private-network blocking.
4. **Demonstrate Failure & Recovery**: Add a failing endpoint (e.g., `https://httpbin.org/status/500`), observe the `Offline` badge, open Incident Log, and single Downtime notification. Then click **Check Now** on a healthy site or switch to a 200 URL to demonstrate incident resolution and Recovery notification.
5. **Show History & Persistence**: Click **History** on any website to view its individual response-time chart and check logs, then restart the app/container to confirm SQLite persistence.
