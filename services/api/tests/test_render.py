from witness_api.orchestrator import pr_title
from witness_core import job as J


def test_jira_refuses_odd_issue_refs():
    import asyncio

    import pytest

    from witness_api.jira import Jira, JiraError

    j = Jira("https://example.invalid", "t")
    for bad in ("../../myself", "KAN-1/comment", "kan-1?x", ""):
        with pytest.raises(JiraError):
            asyncio.run(j.issue(bad))


def issue(summary: str) -> J.IssueSpec:
    return J.IssueSpec(key="KAN-1", summary=summary, description="", comments=[])


def test_pr_title_reads_as_a_sentence():
    assert pr_title(issue("Discounted prices are a cent off."), True) == "Fix KAN-1: discounted prices are a cent off"


def test_pr_title_keeps_acronyms():
    assert pr_title(issue("API returns 500"), False) == "Reproduce KAN-1: API returns 500"


def test_rovo_assignment_message_is_parsed():
    from witness_api.orchestrator import parse_invocation

    msg = {"parts": [
        {"text": "You have been assigned to a work item."},
        {"data": {"invocationType": "ISSUE_MANUAL_TRIGGER",
                  "issue": {"id": "66400", "fields": {"key": "SHOP-1", "summary": "x"}}}},
        {"data": {"browsingContext": {"url": "https://x.atlassian.net/browse/SHOP-1", "product": "jira"}}},
    ]}  # fmt: skip
    inv, item, text = parse_invocation(msg)
    assert inv == "ISSUE_MANUAL_TRIGGER"
    assert item["fields"]["key"] == "SHOP-1"
