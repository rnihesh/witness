"""Read a test run's exit code and output and decide: passed, failed (caught the bug), error (never ran), timeout.

"failed" must mean the test ran and an assertion or the code under test failed. A test that cannot import,
compile or collect is "error": it proves nothing, and bisect treats it as "skip".
"""

from __future__ import annotations

import re

from witness_core.job import TestOutcome

_ERROR_MARKERS = [
    r"ERROR collecting", r"ImportError while importing", r"ModuleNotFoundError", r"SyntaxError",
    r"Test suite failed to run", r"Cannot find module", r"COMPILATION ERROR", r"cannot find symbol",
    r"error: no tests ran", r"no tests ran", r"collected 0 items", r"No tests found",
    r"command not found", r"Could not resolve dependencies", r"error TS\d+",
]  # fmt: skip
_FAIL_MARKERS = [
    r"AssertionError", r"assert ", r"FAILED ", r"\bexpect\(", r"✕", r"Expected", r"Received",
    r"Tests run: \d+, Failures: [1-9]", r"Tests run: \d+, Failures: \d+, Errors: [1-9]", r"\d+ failed",
    r"Traceback", r"Exception",
]  # fmt: skip


def classify(framework: str, exit_code: int | None, output: str, timed_out: bool = False) -> TestOutcome:
    if timed_out or exit_code is None:
        return TestOutcome.timeout
    if exit_code == 0:
        return TestOutcome.passed
    fw = framework.lower()
    if fw == "pytest":
        # pytest: 1 = tests failed, 2 = interrupted, 3 = internal error, 4 = usage error, 5 = no tests collected
        if exit_code != 1 or re.search(r"ERROR collecting|errors? during collection", output):
            return TestOutcome.error
        return TestOutcome.failed
    tail = output[-20000:]
    has_error = any(re.search(p, tail) for p in _ERROR_MARKERS)
    has_fail = any(re.search(p, tail) for p in _FAIL_MARKERS)
    if fw in ("junit", "maven", "gradle"):
        if re.search(r"Tests run: \d+, Failures: [1-9]|Tests run: \d+, Failures: \d+, Errors: [1-9]", tail):
            return TestOutcome.failed
        return TestOutcome.error
    if has_error and not has_fail:
        return TestOutcome.error
    if exit_code in (126, 127):
        return TestOutcome.error
    return TestOutcome.failed
