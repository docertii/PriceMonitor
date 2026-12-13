"""Start the local website and its scheduler together. Ctrl+C stops both."""
from pathlib import Path
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ['PYTHONUTF8'] = '1'
URL = 'http://127.0.0.1:8002/'
children = []


def main():
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', 8002)) == 0:
            print('Port 8002 is already in use. Close the other launcher first.')
            return 1
    for args in (['migrate', '--noinput'], ['seed_catalog']):
        subprocess.run([sys.executable, 'manage.py', *args], check=True)
    try:
        children.append(subprocess.Popen([sys.executable, 'manage.py', 'runserver', '127.0.0.1:8002', '--noreload', '--insecure']))
        children.append(subprocess.Popen([sys.executable, 'manage.py', 'run_scheduler']))
        for _ in range(60):
            if any(p.poll() is not None for p in children):
                raise RuntimeError('A server process stopped. See the messages above.')
            try:
                with urllib.request.urlopen(URL, timeout=1) as response:
                    if response.status == 200: break
            except OSError:
                time.sleep(.5)
        else:
            raise RuntimeError('The website did not start in time.')
        print('\nOpen ' + URL + ' — keep this window open. Ctrl+C stops the app.\n')
        if '--no-browser' not in sys.argv:
            webbrowser.open(URL)
        while all(p.poll() is None for p in children):
            time.sleep(1)
    except KeyboardInterrupt:
        print('\nStopping...')
    finally:
        for process in children:
            if process.poll() is None: process.terminate()
        for process in children:
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill(); process.wait()
    return 0


if __name__ == '__main__':
    sys.exit(main())
