# =========================================================================
#  SOL - Entry Point
# =========================================================================

import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import threading
import webbrowser
import time
import socket
from api.server import app

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def start_flask():
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)

if __name__ == "__main__":
    print("Starting SOL...")
    if not is_port_in_use(5000):
        t = threading.Thread(target=start_flask, daemon=True)
        t.start()
        time.sleep(2)
    webbrowser.open("http://127.0.0.1:5000")
    while True:
        time.sleep(1)