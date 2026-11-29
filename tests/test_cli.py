from importlib.metadata import entry_points

import pytest


def test_costops_command_reports_its_version(capsys):
    (costops,) = entry_points(group="console_scripts", name="costops")
    main = costops.load()

    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == "costops 0.1.0.dev0"
