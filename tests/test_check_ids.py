# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
import subprocess

import pytest

from tools.check_ids import main, missing_ids


@pytest.fixture
def repository(tmp_path):
    def git(*args):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    (tmp_path / "applications").mkdir()
    (tmp_path / "applications/alpha.yaml").write_text("id: alpha\n")
    git("init", "-b", "main")
    git("add", ".")
    git("commit", "-m", "start", "--no-gpg-sign")
    return tmp_path


def test_removed_id_is_reported(repository):
    (repository / "applications/alpha.yaml").unlink()
    assert missing_ids(repository, "main") == ["applications/alpha"]


def test_new_id_is_fine(repository):
    (repository / "applications/beta.yaml").write_text("id: beta\n")
    assert missing_ids(repository, "main") == []


def test_unknown_base_is_skipped(repository, capsys):
    assert main(repository) == 0
    assert "skipped: no origin/main" in capsys.readouterr().out
