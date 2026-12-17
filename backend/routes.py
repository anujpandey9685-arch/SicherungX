"""All HTTP routes: dashboard pages, dashboard data APIs, and agent APIs."""
import datetime
import os
import sqlite3
import sys

from flask import (Blueprint, jsonify, redirect, render_template, request,
                   url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from werkzeug.security import check_password_hash, generate_password_hash

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
from utils.logger import setup_logger  # noqa: E402

logger = setup_logger('backend', 'backend.log')

main_bp = Blueprint('main', __name__)
api_bp = Blueprint('api', __name__)
login_manager = LoginManager()

# The detector is loaded lazily and may be None if the model is missing;
# the system still records activity, just without a risk score.
try:
    from ai_model.detector import BehaviorDetector
    detector = BehaviorDetector(config.MODEL_PATH, config.RISK_THRESHOLD)
    logger.info("AI detector loaded.")
except Exception as e:  # noqa: BLE001
    logger.error("AI detector unavailable: %s", e)
    detector = None


# --------------------------------------------------------------------------- #
#  DB helpers
# --------------------------------------------------------------------------- #
def db():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def audit(action, performed_by, target, details):
    conn = db()
    try:
        conn.execute(
            "INSERT INTO audit_logs (action, performed_by, target, details) "
            "VALUES (?, ?, ?, ?)", (action, performed_by, target, details))
        conn.commit()
    finally:
        conn.close()


def local_hour():
    """Hour of day (0-23) in the configured local timezone."""
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=config.TZ_OFFSET_HOURS)
    return now.hour


def verify_agent_key():
    return request.headers.get('X-Agent-Key') == config.AGENT_API_KEY


# --------------------------------------------------------------------------- #
#  Auth
# --------------------------------------------------------------------------- #
class User(UserMixin):
    def __init__(self, row):
        self.id = row['id']
        self.username = row['username']
        self.email = row['email']
        self.role = row['role']
        self.full_name = row['full_name']


@login_manager.user_loader
def load_user(user_id):
    conn = db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return User(row) if row else None


def admin_only():
    return current_user.is_authenticated and current_user.role == 'admin'


@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        conn = db()
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (username, username)).fetchone()
        conn.close()
        if row and check_password_hash(row['password_hash'], password):
            login_user(User(row))
            audit("LOGIN", row['username'], row['username'], "Signed in")
            return redirect(url_for('main.dashboard'))
        return render_template('login.html', error='Invalid username or password')
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('login.html')


@main_bp.route('/logout')
@login_required
def logout():
    audit("LOGOUT", current_user.username, current_user.username, "Signed out")
    logout_user()
    return redirect(url_for('main.login'))


# --------------------------------------------------------------------------- #
#  Pages
# --------------------------------------------------------------------------- #
@main_bp.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)


@main_bp.route('/alerts')
@login_required
def alerts_page():
    return render_template('alerts.html', user=current_user)


@main_bp.route('/devices')
@login_required
def devices_page():
    return render_template('devices.html', user=current_user)


@main_bp.route('/audit')
@login_required
def audit_page():
    if not admin_only():
        return redirect(url_for('main.dashboard'))
    return render_template('audit.html', user=current_user)


# --------------------------------------------------------------------------- #
#  Dashboard data APIs  (admin only – these expose everyone's activity)
# --------------------------------------------------------------------------- #
@api_bp.route('/stats')
@login_required
def stats():
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    total_logs = conn.execute("SELECT COUNT(*) FROM activity_logs").fetchone()[0]
    total_alerts = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    low = conn.execute("SELECT COUNT(*) FROM activity_logs WHERE risk_score < 40").fetchone()[0]
    med = conn.execute("SELECT COUNT(*) FROM activity_logs WHERE risk_score >= 40 AND risk_score < 70").fetchone()[0]
    high = conn.execute("SELECT COUNT(*) FROM activity_logs WHERE risk_score >= 70").fetchone()[0]
    active = conn.execute(
        "SELECT COUNT(*) FROM devices WHERE (julianday('now') - julianday(last_seen)) * 86400 < ?",
        (config.OFFLINE_AFTER_SECONDS,)).fetchone()[0]
    conn.close()
    return jsonify({
        'total_logs': total_logs,
        'total_alerts': total_alerts,
        'active_devices': active,
        'risk_distribution': {'low': low, 'medium': med, 'high': high},
    })


@api_bp.route('/logs')
@login_required
def logs():
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    rows = conn.execute(
        "SELECT id, timestamp || 'Z' AS timestamp, username, device_id, "
        "activity_type, details, risk_score, is_anomaly "
        "FROM activity_logs ORDER BY id DESC LIMIT 100").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@api_bp.route('/alerts')
@login_required
def alerts_data():
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    rows = conn.execute(
        "SELECT id, timestamp || 'Z' AS timestamp, username, device_id, "
        "activity_type, risk_score, alert_status "
        "FROM alerts ORDER BY id DESC LIMIT 100").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@api_bp.route('/alerts/unread-count')
@login_required
def unread_count():
    if not admin_only():
        return jsonify({'count': 0})
    conn = db()
    c = conn.execute("SELECT COUNT(*) FROM alerts WHERE alert_status = 'Triggered'").fetchone()[0]
    conn.close()
    return jsonify({'count': c})


@api_bp.route('/alerts/<int:alert_id>/ack', methods=['POST'])
@login_required
def ack_alert(alert_id):
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    conn.execute("UPDATE alerts SET alert_status = 'Acknowledged' WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()
    audit("ACK_ALERT", current_user.username, str(alert_id), "Acknowledged alert")
    return jsonify({'status': 'ok'})


@api_bp.route('/devices')
@login_required
def devices_data():
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    rows = conn.execute(
        "SELECT d.id, d.device_id, d.device_name, d.ip_address, d.os_info, "
        "d.system_username, d.is_blocked, d.last_seen || 'Z' AS last_seen, "
        "u.username AS owner "
        "FROM devices d LEFT JOIN users u ON u.id = d.user_id "
        "ORDER BY d.last_seen DESC").fetchall()
    conn.close()
    now = datetime.datetime.utcnow()
    out = []
    for r in rows:
        d = dict(r)
        d['status'] = 'offline'
        try:
            seen = datetime.datetime.strptime(r['last_seen'].replace('Z', ''), '%Y-%m-%d %H:%M:%S')
            if (now - seen).total_seconds() < config.OFFLINE_AFTER_SECONDS:
                d['status'] = 'active'
        except (TypeError, ValueError):
            pass
        out.append(d)
    return jsonify(out)


@api_bp.route('/devices/<device_id>/block', methods=['POST'])
@login_required
def block_device(device_id):
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    conn.execute("UPDATE devices SET is_blocked = 1 WHERE device_id = ?", (device_id,))
    conn.commit()
    conn.close()
    audit("BLOCK_DEVICE", current_user.username, device_id, "Marked device blocked")
    return jsonify({'status': 'ok'})


@api_bp.route('/devices/<device_id>/unblock', methods=['POST'])
@login_required
def unblock_device(device_id):
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    conn.execute("UPDATE devices SET is_blocked = 0 WHERE device_id = ?", (device_id,))
    conn.commit()
    conn.close()
    audit("UNBLOCK_DEVICE", current_user.username, device_id, "Cleared device block")
    return jsonify({'status': 'ok'})


@api_bp.route('/audit')
@login_required
def audit_data():
    if not admin_only():
        return jsonify({'error': 'Forbidden'}), 403
    conn = db()
    rows = conn.execute(
        "SELECT id, timestamp || 'Z' AS timestamp, action, performed_by, target, details "
        "FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# --------------------------------------------------------------------------- #
#  Agent APIs  (authenticated with the shared agent key)
# --------------------------------------------------------------------------- #
@api_bp.route('/agent/login', methods=['POST'])
def agent_login():
    if not verify_agent_key():
        return jsonify({'error': 'Bad agent key'}), 401
    data = request.get_json(silent=True) or {}
    username = data.get('username')
    password = data.get('password')
    device_id = data.get('device_id')
    if not all([username, password, device_id]):
        return jsonify({'error': 'Missing fields'}), 400

    conn = db()
    row = conn.execute("SELECT * FROM users WHERE username = ? OR email = ?",
                       (username, username)).fetchone()
    if not (row and check_password_hash(row['password_hash'], password)):
        conn.close()
        return jsonify({'error': 'Invalid credentials'}), 401

    existing = conn.execute("SELECT id, is_blocked FROM devices WHERE device_id = ?",
                            (device_id,)).fetchone()
    if existing and existing['is_blocked'] == 1:
        conn.close()
        return jsonify({'error': 'Device blocked by administrator'}), 403

    if existing:
        conn.execute(
            "UPDATE devices SET user_id=?, device_name=?, ip_address=?, os_info=?, "
            "system_username=?, last_seen=datetime('now') WHERE device_id=?",
            (row['id'], data.get('device_name'), data.get('ip_address'),
             data.get('os_info'), data.get('system_username'), device_id))
    else:
        conn.execute(
            "INSERT INTO devices (user_id, device_id, device_name, ip_address, "
            "os_info, system_username) VALUES (?, ?, ?, ?, ?, ?)",
            (row['id'], device_id, data.get('device_name'), data.get('ip_address'),
             data.get('os_info'), data.get('system_username')))
    conn.commit()
    conn.close()
    audit("DEVICE_BIND", row['username'], data.get('device_name') or device_id,
          "Agent bound device")
    return jsonify({'status': 'ok', 'username': row['username']})


@api_bp.route('/agent/submit', methods=['POST'])
def agent_submit():
    if not verify_agent_key():
        return jsonify({'error': 'Bad agent key'}), 401
    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'No data'}), 400
    if not isinstance(data, list):
        data = [data]

    conn = db()
    command = 'none'
    try:
        for item in data:
            username = item.get('username')
            device_id = item.get('device_id')
            if not username or not device_id:
                continue

            dev = conn.execute("SELECT is_blocked FROM devices WHERE device_id = ?",
                               (device_id,)).fetchone()
            if dev:
                if dev['is_blocked'] == 1:
                    command = 'blocked'
                conn.execute("UPDATE devices SET last_seen = datetime('now') "
                             "WHERE device_id = ?", (device_id,))

            if item.get('activity_type') == 'HEARTBEAT':
                continue

            files = int(item.get('files_accessed', 0) or 0)
            data_mb = float(item.get('data_transfer_mb', 0.0) or 0.0)
            activity_type = item.get('activity_type', 'UNKNOWN')
            usb = 1 if str(activity_type).startswith('USB') else 0

            is_anomaly, risk = 0, 0.0
            if detector:
                is_anomaly, risk = detector.analyze(files, data_mb, usb, local_hour())

            conn.execute(
                "INSERT INTO activity_logs (username, device_id, activity_type, "
                "details, files_accessed, data_transfer_mb, risk_score, is_anomaly) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (username, device_id, activity_type, item.get('details'),
                 files, data_mb, risk, is_anomaly))

            if risk >= config.RISK_THRESHOLD:
                conn.execute(
                    "INSERT INTO alerts (username, device_id, activity_type, "
                    "risk_score, alert_status) VALUES (?, ?, ?, ?, 'Triggered')",
                    (username, device_id, activity_type, risk))
                logger.warning("ALERT %s %s risk=%s", username, activity_type, risk)

        conn.commit()
    except Exception as e:  # noqa: BLE001
        logger.error("submit error: %s", e)
        conn.rollback()
        return jsonify({'error': 'Server error'}), 500
    finally:
        conn.close()
    return jsonify({'status': 'ok', 'command': command}), 201
