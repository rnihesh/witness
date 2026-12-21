from witness_api.orchestrator import pr_title
from witness_core import job as J


def issue(summary: str) -> J.IssueSpec:
    return J.IssueSpec(key="KAN-1", summary=summary, description="", comments=[])


def test_pr_title_reads_as_a_sentence():
    assert pr_title(issue("Discounted prices are a cent off."), True) == "Fix KAN-1: discounted prices are a cent off"


def test_pr_title_keeps_acronyms():
    assert pr_title(issue("API returns 500"), False) == "Reproduce KAN-1: API returns 500"
