import subprocess

from witness_runner.gitops import changed_files


def sh(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True)


async def test_generated_lockfile_is_left_out_but_a_tracked_one_is_kept(tmp_path):
    sh(tmp_path, "init", "-q")
    (tmp_path / "app.py").write_text("a = 1\n")
    (tmp_path / "yarn.lock").write_text("one\n")
    sh(tmp_path, "add", "-A")
    sh(tmp_path, "commit", "-qm", "base")
    (tmp_path / "app.py").write_text("a = 2\n")
    (tmp_path / "yarn.lock").write_text("two\n")
    (tmp_path / "uv.lock").write_text("generated\n")
    (tmp_path / "helper.py").write_text("b = 1\n")
    assert await changed_files(tmp_path, "HEAD", exclude=[]) == ["app.py", "yarn.lock", "helper.py"]


def test_clone_refuses_private_hosts(tmp_path):
    import asyncio

    import pytest

    from witness_runner import gitops

    for url in ("https://127.0.0.1/x.git", "https://localhost/x.git", "http://169.254.169.254/x.git"):
        with pytest.raises(gitops.GitError):
            asyncio.run(gitops.clone(url, tmp_path / "r", "HEAD"))
