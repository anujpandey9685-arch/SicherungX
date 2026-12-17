"""SicherungX endpoint agent (basic, transparent edition).

This agent is meant to run on a device WITH the knowledge and consent of the
person using it (e.g. a company laptop under an agreed monitoring policy). It:

  * asks the user to sign in (that sign-in is the consent step),
  * prints clearly what it is monitoring,
  * reports USB, file and network activity every interval,
  * sends a heartbeat so the console shows the device as active.

It does NOT hide itself and does NOT take control of the machine. If an admin
marks the device as blocked, the agent simply stops reporting and prints a
notice; it is up to the user/admin to act on that.

Usage:
    python agent/agent.py --server http://127.0.0.1:5000 --username alice

Platform notes:
    * USB detection uses psutil disk partitions (works on Windows/Linux/macOS).
    * File monitoring uses watchdog on a folder you choose (--watch).
    * Network monitoring uses psutil counters (bytes SENT, i.e. uploads).
"""
import argparse
import getpass
import os
import platform
import socket
import threading
import time
import uuid

import psutil
import requests

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    HAVE_WATCHDOG = True
except Exception:  # noqa: BLE001
    HAVE_WATCHDOG = False

HEARTBEAT_INTERVAL = 15   # seconds
SAMPLE_INTERVAL = 60      # seconds between file/network samples

_queue = []
_lock = threading.Lock()


def enqueue(username, device_id, activity_type, details, files=0, data_mb=0.0):
    with _lock:
        _queue.append({
            'username': username,
            'device_id': device_id,
            'activity_type': activity_type,
            'details': details,
            'files_accessed': files,
            'data_transfer_mb': round(data_mb, 2),
        })


# --------------------------------------------------------------------------- #
#  Monitors
# --------------------------------------------------------------------------- #
def removable_mounts():
    mounts = set()
    for p in psutil.disk_partitions(all=False):
        opts = (p.opts or '').lower()
        if 'removable' in opts or 'cdrom' in opts or '/media' in p.mountpoint or '/run/media' in p.mountpoint:
            mounts.add(p.mountpoint)
    return mounts


def usb_monitor(username, device_id, stop):
    current = removable_mounts()
    while not stop.is_set():
        time.sleep(2)
        new = removable_mounts()
        for m in new - current:
            enqueue(username, device_id, 'USB_INSERTED', f'Removable drive attached: {m}')
            print(f'[usb] inserted {m}')
        for m in current - new:
            enqueue(username, device_id, 'USB_REMOVED', f'Removable drive removed: {m}')
            print(f'[usb] removed {m}')
        current = new


class _Counter(FileSystemEventHandler if HAVE_WATCHDOG else object):
    def __init__(self):
        self.n = 0
        self.lock = threading.Lock()

    def _bump(self):
        with self.lock:
            self.n += 1

    def on_created(self, event):
        if not event.is_directory:
            self._bump()

    def on_modified(self, event):
        if not event.is_directory:
            self._bump()

    def take(self):
        with self.lock:
            n, self.n = self.n, 0
            return n


def file_monitor(username, device_id, watch_path, stop):
    if not HAVE_WATCHDOG:
        print('[file] watchdog not installed; file monitoring disabled')
        return
    if not os.path.isdir(watch_path):
        print(f'[file] watch path does not exist: {watch_path}; disabled')
        return
    handler = _Counter()
    obs = Observer()
    obs.schedule(handler, watch_path, recursive=True)
    obs.start()
    print(f'[file] watching {watch_path}')
    try:
        while not stop.is_set():
            time.sleep(SAMPLE_INTERVAL)
            n = handler.take()
            if n > 0:
                enqueue(username, device_id, 'FILE_ACTIVITY',
                        f'{n} file create/modify events', files=n)
                print(f'[file] {n} events')
    finally:
        obs.stop()
        obs.join()


def network_monitor(username, device_id, stop):
    last = psutil.net_io_counters().bytes_sent
    while not stop.is_set():
        time.sleep(SAMPLE_INTERVAL)
        now = psutil.net_io_counters().bytes_sent
        mb = (now - last) / (1024 * 1024)
        last = now
        if mb > 1.0:  # only report meaningful uploads
            enqueue(username, device_id, 'NETWORK_ACTIVITY',
                    f'{mb:.1f} MB uploaded in last minute', data_mb=mb)
            print(f'[net] {mb:.1f} MB up')


# --------------------------------------------------------------------------- #
#  Main loop
# --------------------------------------------------------------------------- #
def run():
    ap = argparse.ArgumentParser(description='SicherungX endpoint agent')
    ap.add_argument('--server', default=os.getenv('SICHERUNGX_SERVER', 'http://127.0.0.1:5000'))
    ap.add_argument('--key', default=os.getenv('AGENT_API_KEY', 'change-this-agent-key'))
    ap.add_argument('--username', help='dashboard username/email (prompted if omitted)')
    ap.add_argument('--watch', default=os.path.expanduser('~'),
                    help='folder to monitor for file activity')
    args = ap.parse_args()

    server = args.server.rstrip('/')
    api = f'{server}/api/agent'
    headers = {'X-Agent-Key': args.key}

    device_id = str(uuid.getnode())
    device_name = socket.gethostname()
    try:
        ip = socket.gethostbyname(device_name)
    except Exception:  # noqa: BLE001
        ip = '0.0.0.0'
    os_info = f'{platform.system()} {platform.release()}'
    try:
        system_user = getpass.getuser()
    except Exception:  # noqa: BLE001
        system_user = 'unknown'

    print('=' * 60)
    print('  SicherungX endpoint agent')
    print('  This device will be monitored (USB / files / uploads).')
    print('  Signing in registers your consent to that monitoring.')
    print('=' * 60)

    username = args.username or input('Dashboard username/email: ').strip()
    password = getpass.getpass('Password: ')

    resp = requests.post(f'{api}/login', headers=headers, timeout=10, json={
        'username': username, 'password': password, 'device_id': device_id,
        'device_name': device_name, 'ip_address': ip, 'os_info': os_info,
        'system_username': system_user,
    })
    if resp.status_code != 200:
        print('Login failed:', resp.json().get('error', resp.status_code))
        return
    username = resp.json()['username']
    print(f'Bound as {username}. Monitoring started. Press Ctrl+C to stop.\n')

    stop = threading.Event()
    threads = [
        threading.Thread(target=usb_monitor, args=(username, device_id, stop), daemon=True),
        threading.Thread(target=file_monitor, args=(username, device_id, args.watch, stop), daemon=True),
        threading.Thread(target=network_monitor, args=(username, device_id, stop), daemon=True),
    ]
    for t in threads:
        t.start()

    try:
        while True:
            time.sleep(HEARTBEAT_INTERVAL)
            enqueue(username, device_id, 'HEARTBEAT', 'alive')
            with _lock:
                if not _queue:
                    continue
                batch = list(_queue)
                _queue.clear()
            try:
                r = requests.post(f'{api}/submit', headers=headers, json=batch, timeout=15)
                if r.status_code == 201:
                    if r.json().get('command') == 'blocked':
                        print('\n[notice] Administrator has blocked this device. '
                              'Monitoring paused. Contact your admin.')
                        stop.set()
                        break
                else:
                    with _lock:
                        _queue.extend(batch)   # requeue on rejection
            except requests.RequestException:
                with _lock:
                    _queue.extend(batch)       # offline: keep for later
                print('[net] server unreachable, queued logs for retry')
    except KeyboardInterrupt:
        print('\nStopping agent...')
        stop.set()
        time.sleep(1)


if __name__ == '__main__':
    run()
