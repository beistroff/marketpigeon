import json

from click.testing import CliRunner

from marketpigeon import __version__
from marketpigeon.cli import cli


def test_help_lists_command_groups():
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "config" in result.output


def test_version():
    result = CliRunner().invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_config_show_prints_compact_json(monkeypatch):
    monkeypatch.setenv("SENTINEL_SIM_TABLE", "sim-test")
    result = CliRunner().invoke(cli, ["config", "show"])
    assert result.exit_code == 0
    assert len(result.stdout.strip().splitlines()) == 1
    settings = json.loads(result.stdout)
    assert settings["sim_table"] == "sim-test"
    assert settings["region"] == "us-east-1"


def test_bad_setting_is_one_json_error_line(monkeypatch):
    monkeypatch.setenv("SENTINEL_KEYS", "ssm")  # the value v0.2.0 took
    result = CliRunner().invoke(cli, ["config", "show"])
    assert result.exit_code == 1
    error = json.loads(result.stdout)["error"]
    assert error.startswith("SENTINEL_KEYS: ")
    assert "/my/keys/" in error
