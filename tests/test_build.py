# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
import pytest

from flowsignia.build import main


def test_command_prints_usage():
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
