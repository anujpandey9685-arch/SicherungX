"""Central configuration for SicherungX (basic edition).

All values can be overridden with environment variables (see .env.example).
"""
import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

# --- Paths ---
DB_PATH = os.path.join(BASE_DIR, 'database', 'sicherungx.db')
MODEL_PATH = os.path.join(BASE_DIR, 'ai_model', 'isolation_forest.pkl')
TEMPLATE_DIR = os.path.join(BASE_DIR, 'dashboard', 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'dashboard', 'static')

# --- Server ---
HOST = os.getenv('HOST_IP', '127.0.0.1')
PORT = int(os.getenv('PORT', 5000))
SECRET_KEY = os.getenv('SECRET_KEY', 'change-me-in-production')

# --- Agent auth ---
# The shared key the agent must send in the X-Agent-Key header.
AGENT_API_KEY = os.getenv('AGENT_API_KEY', 'change-this-agent-key')

# --- Risk scoring ---
# A log with risk_score above this is treated as an anomaly / raises an alert.
RISK_THRESHOLD = float(os.getenv('RISK_THRESHOLD', 70))

# Local timezone offset (hours) used to compute the "hour of day" feature so the
# AI judges off-hours activity by the user's clock, not the server's UTC clock.
TZ_OFFSET_HOURS = float(os.getenv('TZ_OFFSET_HOURS', 5.5))

# Seconds since last heartbeat before a device is considered offline.
OFFLINE_AFTER_SECONDS = int(os.getenv('OFFLINE_AFTER_SECONDS', 45))
