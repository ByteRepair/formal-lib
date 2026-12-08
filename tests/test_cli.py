import subprocess
import sys

from formal_lib.__about__ import __version__


def test_version_flag():
    out = subprocess.run(
        [sys.executable, "-m", "formal_lib", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip() == f"formal-lib {__version__}"
