"""Tries to break out of the real sandbox container."""

import asyncio
from typing import Any

import pytest

from app.python.execute import ProgramResult, execute_python
from app.settings import Settings


def run(code: str, results: list[list[dict[str, Any]]] | None = None) -> ProgramResult:
    return asyncio.run(execute_python(Settings.from_env(), code, results or []))


def test_it_calculates_with_the_query_results() -> None:
    rows = [{"month": "2018-03", "refunds": 295}, {"month": "2018-02", "refunds": 247}]
    code = "a, b = (row['refunds'] for row in results[0])\nprint(round(100 * (a - b) / b, 1))"

    assert run(code, [rows]) == ProgramResult(output="19.4", error=None)


def test_a_broken_program_gives_its_error() -> None:
    result = run("print(1 / 0)")

    assert result.output is None
    assert result.error is not None and "ZeroDivisionError" in result.error


# What each program tries, the code, and the reason it must fail. Without the reason,
# a typo in the code would look like a blocked attack.
ATTACKS = {
    "use the internet": (
        "import socket; socket.create_connection(('1.1.1.1', 53), 2)",
        "Network is unreachable",
    ),
    "reach the database": (
        "import socket; socket.create_connection(('postgres', 5432), 2)",
        "name resolution",
    ),
    "reach the API": (
        "import socket; socket.create_connection(('backend', 8000), 2)",
        "name resolution",
    ),
    "write to the disk": ("open('/hacked', 'w').write('x')", "Read-only file system"),
    "write to /tmp": ("open('/tmp/hacked', 'w').write('x')", "Permission denied"),
    "write to shared memory": ("open('/dev/shm/hacked', 'w').write('x')", "No such file"),
    "leave a message queue": ("open('/dev/mqueue/hacked', 'w').write('x')", "Too many open files"),
    "write next to the socket": (
        "open('/run/sandbox/hacked', 'w').write('x')",
        "Permission denied",
    ),
    "call the sandbox from inside": (
        "import socket; s = socket.socket(socket.AF_UNIX); s.connect('/run/sandbox/python.sock')",
        "Permission denied",
    ),
    "stop the server": ("import os; os.kill(1, 9)", "Operation not permitted"),
    "read the server's settings": ("open('/proc/1/environ').read()", "Permission denied"),
    "read the password file": ("open('/etc/shadow').read()", "Permission denied"),
    "become admin": ("import os; os.setuid(0)", "Operation not permitted"),
    "start another process": ("import os; os.fork()", "Resource temporarily unavailable"),
    "run a shell": (
        "import subprocess; subprocess.run(['sh', '-c', 'id'], check=True)",
        "Resource temporarily unavailable",
    ),
    "raise its own limits": (
        "import resource; resource.setrlimit(resource.RLIMIT_NPROC, (1000, 1000))",
        "not allowed to raise maximum limit",
    ),
    "fill the memory": ("x = bytearray(2_000_000_000)", "MemoryError"),
    "run forever": ("while True: pass", "longer than 5 seconds"),
    "sleep forever": ("import time; time.sleep(3600)", "longer than 5 seconds"),
    "print forever": ("while True: print('x' * 1000)", "File too large"),
}


@pytest.mark.parametrize(("attack", "reason"), ATTACKS.values(), ids=ATTACKS.keys())
def test_attacks_are_blocked(attack: str, reason: str) -> None:
    result = run(f"{attack}\nprint('ESCAPED')")

    assert result.output is None
    assert result.error is not None and reason in result.error
    # The sandbox still works afterwards.
    assert run("print(2 + 2)").output == "4"


def test_there_are_no_secrets_inside() -> None:
    result = run("import os; print(dict(os.environ))")

    assert result.output is not None
    # Python adds LC_CTYPE by itself.
    assert result.output in ("{}", "{'LC_CTYPE': 'C.UTF-8'}")


def test_programs_cannot_leave_anything_for_the_next_one() -> None:
    run("import builtins; builtins.leaked = 1")

    assert run("import builtins; print(hasattr(builtins, 'leaked'))").output == "False"
