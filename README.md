# SicherungX — Data Leak Prevention (Basic Edition)

A small, working DLP / endpoint-monitoring system:

- a **Flask** web console (SQLite storage, Tailwind UI),
- a **transparent Python agent** that reports USB / file / upload activity,
- an **Isolation Forest** model that scores each event 0–100 and raises alerts.

> **Use responsibly.** This agent is for devices monitored *with the knowledge
> and consent of the person using them* (for example, company laptops under an
> agreed policy). The agent shows what it does and requires the user to sign in.
> Monitoring people without consent may be illegal in your jurisdiction.

---

## Tech stack
Python · Flask · Flask-Login · Waitress · SQLite · scikit-learn · pandas ·
psutil · watchdog · Tailwind CSS (CDN).

---

## Quick start

```bash
# 1. install
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. configure
cp .env.example .env           # then edit SECRET_KEY, AGENT_API_KEY, ADMIN_PASSWORD

# 3. train the AI model
python ai_model/dataset_gen.py
python ai_model/train.py

# 4. run the server (creates the DB and prints the admin password on first run)
python backend/app.py
```

Open http://127.0.0.1:5000 and sign in as `admin`.

### Run the agent (on the device to be monitored)

```bash
python agent/agent.py --server http://127.0.0.1:5000 --username admin --watch ~/Documents
```

It asks for the password (that sign-in is the consent step), binds the device,
then reports activity. The device appears on the **Devices** page and its
events stream into the **Dashboard**.

---

## How it works

```
 Agent (endpoint)                Backend (Flask)               Console (browser)
 ----------------                ---------------               -----------------
 USB / file / upload    POST     /api/agent/submit   store     Dashboard (live feed)
 sampling + heartbeat  ------->  AI risk score 0-100 ------->  Alerts  (risk >= 70)
 (X-Agent-Key auth)              SQLite tables                 Devices / Audit log
```

- **Risk features:** files accessed, MB uploaded, USB events, hour of day
  (in your local timezone via `TZ_OFFSET_HOURS`).
- **Alerts** fire when a score crosses `RISK_THRESHOLD` (default 70). The same
  threshold decides the `is_anomaly` flag, so the feed and the alerts agree.
- **Block a device:** admins can mark a device blocked on the Devices page. The
  agent is told to stop reporting and shows the user a notice; a blocked device
  also cannot sign back in. The agent does not seize control of the machine.

---

## Project layout

```
SicherungX/
├── backend/        app.py (WSGI entry), routes.py (pages + APIs)
├── agent/          agent.py (cross-platform monitoring agent)
├── ai_model/       dataset_gen.py, train.py, detector.py
├── database/       db_init.py (schema + first admin)
├── dashboard/      templates/ (Tailwind UI, all output HTML-escaped)
├── utils/          logger.py
├── config.py       all settings (env-overridable)
├── Dockerfile      builds server + trains model
└── requirements.txt
```

---

## Notes & limits (basic edition)
- The AI uses a synthetic training set; retrain on real baseline data for real use.
- The agent key is a shared secret — treat it as sensitive and rotate it.
- SQLite + a single Waitress process suit a lab / small deployment. For scale,
  move to PostgreSQL and a multi-worker setup.
- On a hosted platform with an ephemeral disk, point the DB at a persistent volume.
