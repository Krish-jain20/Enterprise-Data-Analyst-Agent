"""Runs small Python programs that a model wrote. This is the only code in the sandbox container.

The container has no network, no secrets and a disk that cannot be written to. See docker-compose.yml.
The app talks to it through a socket file: it sends {"code", "results"} and gets {"output", "error"}.
"""

import json
import os
import resource
import signal
import socketserver
import subprocess
import sys
import tempfile
from pathlib import Path

SOCKET = Path("/run/sandbox/python.sock")

# The program runs as this user. The server is root, so the program cannot stop or change it.
USER = 10001
SECONDS = 5
MEMORY_BYTES = 256 * 1024 * 1024
OUTPUT_BYTES = 20_000

# Gives the program its data in a variable called `results`.
START = """
import json, sys
request = json.load(sys.stdin)
exec(compile(request["code"], "program", "exec"), {"results": request["results"]})
"""


def limit_resources() -> None:
    """Runs in the new process, just before the program starts."""
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT_BYTES, OUTPUT_BYTES))
    # No message queues, the only place left where a program could store something.
    resource.setrlimit(resource.RLIMIT_MSGQUEUE, (0, 0))
    # One process only: the program cannot start others.
    resource.setrlimit(resource.RLIMIT_NPROC, (1, 1))


def run(request: bytes) -> dict[str, str | None]:
    # Output goes to files, because the limit on file size also stops endless printing.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(  # noqa: S603 (running unknown code is the job of this file)
            [sys.executable, "-I", "-S", "-c", START],
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=errors,
            env={},
            cwd="/",
            user=USER,
            group=USER,
            extra_groups=[],
            start_new_session=True,
            preexec_fn=limit_resources,
        )
        try:
            process.communicate(request, timeout=SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            return {"output": None, "error": f"The program took longer than {SECONDS} seconds."}
        output.seek(0)
        errors.seek(0)
        if process.returncode != 0:
            reason = errors.read().decode(errors="replace").strip()[-1000:]
            return {"output": None, "error": reason or "The program was stopped."}
        return {"output": output.read().decode(errors="replace").strip(), "error": None}


class Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.wfile.write(json.dumps(run(self.rfile.read())).encode())


def main() -> None:
    SOCKET.unlink(missing_ok=True)
    # One program at a time, so programs cannot affect each other.
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        SOCKET.chmod(0o666)
        server.serve_forever()


if __name__ == "__main__":
    main()
