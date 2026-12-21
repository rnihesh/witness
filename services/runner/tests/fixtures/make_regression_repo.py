"""Build a small Python repo with 40 commits where commit 27 silently breaks discount rounding.

Usage: python make_regression_repo.py <dest>   (prints the culprit sha)
"""

import subprocess
import sys
from pathlib import Path

PRICING_OK = '''from decimal import ROUND_HALF_UP, Decimal


def apply_discount(price: str, percent: int) -> Decimal:
    """Price after a percentage discount, rounded half-up to cents."""
    p = Decimal(price)
    out = p - p * Decimal(percent) / Decimal(100)
    return out.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
'''

PRICING_BAD = '''from decimal import Decimal


def apply_discount(price: str, percent: int) -> Decimal:
    """Price after a percentage discount, rounded to cents."""
    p = float(price)
    out = p * (100 - percent) / 100
    return Decimal(str(round(out, 2)))
'''


def sh(dest: Path, *args: str) -> str:
    return subprocess.run(args, cwd=dest, check=True, capture_output=True, text=True).stdout.strip()


def commit(dest: Path, msg: str, n: int) -> str:
    env_date = f"2026-11-{1 + n // 2:02d}T10:{n % 60:02d}:00+05:30"
    sh(dest, "git", "add", "-A")
    subprocess.run(["git", "commit", "-qm", msg], cwd=dest, check=True,
                   env={"GIT_AUTHOR_DATE": env_date, "GIT_COMMITTER_DATE": env_date,
                        "GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@example.com",
                        "GIT_COMMITTER_NAME": "Dev", "GIT_COMMITTER_EMAIL": "dev@example.com",
                        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})  # fmt: skip
    return sh(dest, "git", "rev-parse", "HEAD")


def main() -> None:
    dest = Path(sys.argv[1])
    dest.mkdir(parents=True)
    sh(dest, "git", "init", "-q", "-b", "main")
    (dest / "shop").mkdir()
    (dest / "tests").mkdir()
    (dest / "shop/__init__.py").write_text("")
    (dest / "shop/pricing.py").write_text(PRICING_OK)
    (dest / "pyproject.toml").write_text(
        '[project]\nname = "shop"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n'
        '[dependency-groups]\ndev = ["pytest"]\n[tool.pytest.ini_options]\npythonpath = ["."]\n'
    )
    (dest / "tests/test_pricing.py").write_text(
        "from shop.pricing import apply_discount\n\n\ndef test_ten_percent():\n"
        '    assert str(apply_discount("100.00", 10)) == "90.00"\n'
    )
    commit(dest, "Initial pricing module", 0)
    culprit = ""
    for i in range(1, 40):
        log = dest / "CHANGELOG.md"
        log.write_text((log.read_text() if log.exists() else "") + f"- change {i}\n")
        if i == 27:
            (dest / "shop/pricing.py").write_text(PRICING_BAD)
            culprit = commit(dest, "Simplify discount math", i)
        else:
            commit(dest, f"Update changelog ({i})", i)
    print(culprit)


if __name__ == "__main__":
    main()
