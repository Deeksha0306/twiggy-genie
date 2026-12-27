"""Run a suite against a disposable, loopback-only server on Windows or Unix."""

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, open("test.log", "w") as log:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        env = dict(
            os.environ, GEMINI_API_KEY="", DB=str(Path(tmp) / "test.db"), PORT=port
        )
        url = "http://127.0.0.1:" + port
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server:app", "--port", port],
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError("See test.log")
                try:
                    with opener.open(url + "/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError("Startup failed")
            for script in sys.argv[1:] or ["regression.py", "evaluate.py"]:
                subprocess.run([sys.executable, script, url], env=env, check=True)
        finally:
            proc.terminate()
            proc.wait(timeout=15)
