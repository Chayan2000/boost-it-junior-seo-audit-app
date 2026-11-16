"""
tests/test_executable_smoke.py
Verifies that the packaged build exists, launches without crashing, and stays up.

Accepts either packaging layout:
  * onedir (what "Boost It Junior.spec" builds): dist/Boost It Junior/Boost It Junior.exe
  * onefile: dist/Boost It Junior.exe
"""

import os
import subprocess
import time
import unittest


def _find_build():
    dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "dist"))
    candidates = [
        os.path.join(dist, "Boost It Junior", "Boost It Junior.exe"),
        os.path.join(dist, "Boost It Junior.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


class TestExecutableSmoke(unittest.TestCase):
    def test_executable_exists_and_runs(self):
        exe_path = _find_build()
        if exe_path is None:
            self.skipTest("No packaged build in dist/ — run pyinstaller 'Boost It Junior.spec' first.")

        # onedir puts the payload next to the exe, so measure the whole folder
        build_root = os.path.dirname(exe_path)
        total = 0
        for root, _dirs, files in os.walk(build_root):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
        self.assertGreater(total, 25 * 1024 * 1024, f"Build suspiciously small: {total} bytes")

        # DEVNULL, not PIPE: nothing reads the pipes here, so a chatty startup
        # would block on a full pipe buffer and look like a hang.
        proc = subprocess.Popen([exe_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(4.0)
            poll_res = proc.poll()
            self.assertIsNone(poll_res, f"Executable terminated prematurely with code: {poll_res}")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    unittest.main()
