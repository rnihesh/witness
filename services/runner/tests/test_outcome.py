from witness_core.job import TestOutcome
from witness_runner.outcome import classify


def test_pass_and_timeout():
    assert classify("pytest", 0, "1 passed") == TestOutcome.passed
    assert classify("pytest", None, "", timed_out=True) == TestOutcome.timeout


def test_pytest_codes():
    assert classify("pytest", 1, "FAILED tests/test_x.py::test_a - AssertionError") == TestOutcome.failed
    assert classify("pytest", 2, "ERROR collecting tests/test_x.py") == TestOutcome.error
    assert classify("pytest", 1, "ERROR collecting tests/test_x.py\n1 error") == TestOutcome.error
    assert classify("pytest", 5, "collected 0 items") == TestOutcome.error


def test_js():
    out = "FAIL src/a.test.ts\n  ✕ adds\n    expect(received).toBe(expected)\nTests: 1 failed"
    assert classify("vitest", 1, out) == TestOutcome.failed
    assert classify("jest", 1, "Test suite failed to run\nCannot find module './x'") == TestOutcome.error
    assert classify("vitest", 127, "sh: vitest: command not found") == TestOutcome.error


def test_junit():
    assert classify("junit", 1, "Tests run: 3, Failures: 1, Errors: 0") == TestOutcome.failed
    assert classify("junit", 1, "Tests run: 3, Failures: 0, Errors: 2") == TestOutcome.failed
    assert classify("maven", 1, "COMPILATION ERROR\ncannot find symbol") == TestOutcome.error
