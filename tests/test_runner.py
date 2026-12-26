import sys
import tempfile
import time
import unittest
from pathlib import Path

from app.core.runner import ProcessRunner


class ProcessRunnerTests(unittest.TestCase):
    def test_streams_output_and_returns_exit_code(self):
        runner = ProcessRunner()
        output = []
        with tempfile.TemporaryDirectory() as temp:
            code = runner.run_command(
                [sys.executable, "-c", "print('runner-ok')"],
                Path(temp), output.append, timeout=5,
            )
        self.assertEqual(code, 0)
        self.assertIn("runner-ok", output)

    def test_timeout_triggers_even_when_process_is_silent(self):
        runner = ProcessRunner()
        with tempfile.TemporaryDirectory() as temp:
            started = time.monotonic()
            with self.assertRaises(TimeoutError):
                runner.run_command(
                    [sys.executable, "-c", "import time; time.sleep(5)"],
                    Path(temp), lambda _line: None, timeout=1,
                )
            self.assertLess(time.monotonic() - started, 4)


if __name__ == "__main__":
    unittest.main()
