import json
import socket

import boto3
import pytest
from botocore.exceptions import ClientError
from click.testing import CliRunner

from marketpigeon import aws, health, net
from marketpigeon.cli import cli
from marketpigeon.config import HttpSettings

CMC_KEY = "cmc-test-value"
CMC_OK = (
    200,
    {},
    {
        "data": {
            "plan": {"rate_limit_minute": 30},
            "usage": {"current_month": {"credits_left": 14000}},
        }
    },
)


@pytest.fixture
def aws_ready(tables):
    """Both tables and the CMC key, as on a healthy account."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    ssm.put_parameter(Name="/my/keys/cmc_api_key", Value=CMC_KEY, Type="SecureString")


@pytest.fixture
def cmc(server, monkeypatch):
    """A local stand-in for CMC, reached without waits between retries."""
    monkeypatch.setattr(health, "CMC_KEY_INFO_URL", f"{server.base}/v1/key/info")
    fast = HttpSettings(backoff_s=0, min_interval_s={"cmc": 0})
    monkeypatch.setattr(net, "_sessions", {"cmc": net.Session("cmc", fast)})
    return server


@pytest.fixture
def clock(monkeypatch):
    """Fake time for run(): sleeping moves the clock; .slept lists the pauses."""
    state = type("Clock", (), {"now": 0.0, "slept": []})()

    def fake_sleep(seconds):
        state.slept.append(seconds)
        state.now += seconds

    monkeypatch.setattr(health, "monotonic", lambda: state.now)
    monkeypatch.setattr(health, "sleep", fake_sleep)
    return state


def _by_name(results):
    return {r.name: r for r in results}


def test_all_checks_pass(aws_ready, cmc):
    cmc.replies.append(CMC_OK)
    results = _by_name(health.run())
    assert all(r.ok for r in results.values())
    assert results["cmc"].detail == "key valid, 30 requests/min, 14000 credits left"
    assert cmc.seen[0].headers["X-CMC_PRO_API_KEY"] == CMC_KEY


def test_missing_table_is_fatal(aws_ready, cmc):
    boto3.client("dynamodb", region_name="us-east-1").delete_table(TableName="sentinel-sim")
    result = _by_name(health.run())["dynamodb"]
    assert (result.ok, result.fatal, result.detail) == (False, True, "ResourceNotFoundException")


def test_missing_key_is_fatal(aws_ready, cmc):
    boto3.client("ssm", region_name="us-east-1").delete_parameter(Name="/my/keys/cmc_api_key")
    result = _by_name(health.run())["cmc"]
    assert result.fatal
    assert result.detail == "cannot read SSM parameter /my/keys/cmc_api_key: ParameterNotFound"


def test_rejected_key_is_fatal(aws_ready, cmc):
    cmc.replies.append((401, {}))
    result = _by_name(health.run())["cmc"]
    assert (result.ok, result.fatal, result.detail) == (False, True, "HTTP 401")


def test_server_errors_are_transient(aws_ready, cmc):
    cmc.replies.extend([(503, {})] * 4)  # first try + 3 retries in marketpigeon.net
    result = _by_name(health.run())["cmc"]
    assert (result.ok, result.fatal, result.detail) == (False, False, "HTTP 503")


@pytest.fixture
def no_credentials(monkeypatch):
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(var)


def test_no_credentials_are_transient(cmc, no_credentials):
    results = health.run()
    assert all(not r.ok and not r.fatal for r in results)
    assert _by_name(results)["dynamodb"].detail == "NoCredentialsError"


@pytest.mark.parametrize("journal", [None, "dynamodb"])
def test_without_aws_only_a_dynamodb_journal_needs_the_tables(
    cmc, no_credentials, monkeypatch, journal
):
    monkeypatch.delenv("SENTINEL_KEYS")
    monkeypatch.setenv("CMC_API_KEY", CMC_KEY)
    if journal:
        monkeypatch.setenv("SENTINEL_JOURNAL", journal)
    cmc.replies.append(CMC_OK)
    results = _by_name(health.run())
    assert results["cmc"].ok
    assert (results["dynamodb"].ok, results["dynamodb"].fatal) == (journal is None, False)


def test_nothing_set_up_is_not_a_failure(cmc, no_credentials, monkeypatch):
    monkeypatch.delenv("SENTINEL_KEYS")
    monkeypatch.delenv("CMC_API_KEY", raising=False)
    result = CliRunner().invoke(cli, ["health"])
    assert result.exit_code == 0
    checks = json.loads(result.stdout)["checks"]
    assert all(c["detail"].startswith("not set up") for c in checks.values())
    assert cmc.seen == []


def test_wait_retries_transient_failures_until_they_pass(aws_ready, cmc, clock):
    cmc.replies.extend([*[(503, {})] * 4, CMC_OK])
    results = health.run(wait_s=60)
    assert all(r.ok for r in results)
    assert clock.slept == [5.0]


def test_wait_stops_at_once_on_a_fatal_failure(aws_ready, cmc, clock):
    cmc.replies.extend([(503, {})] * 4)
    boto3.client("dynamodb", region_name="us-east-1").delete_table(TableName="sentinel-sim")
    results = _by_name(health.run(wait_s=600))
    assert results["dynamodb"].fatal
    assert clock.slept == []


def test_wait_gives_up_at_the_deadline(aws_ready, cmc, clock):
    cmc.replies.extend([(503, {})] * 12)  # three rounds of 4 requests
    result = _by_name(health.run(wait_s=20))["cmc"]
    assert not result.ok
    assert clock.slept == [5.0, 10.0]


def test_aws_throttling_waits_instead_of_failing(aws_ready, cmc, clock, monkeypatch):
    throttled = {"Error": {"Code": "ThrottlingException"}, "ResponseMetadata": {}}
    calls = []
    real_client = aws.client

    class Throttled:
        def describe_table(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise ClientError(throttled, "DescribeTable")
            return real_client("dynamodb").describe_table(**kwargs)

    def client(service):
        return Throttled() if service == "dynamodb" else real_client(service)

    monkeypatch.setattr(aws, "client", client)
    result = _by_name(health.run(wait_s=60))["dynamodb"]
    assert result.ok
    assert clock.slept == [5.0]


def test_bad_aws_config_fails_at_once(cmc, clock, monkeypatch):
    monkeypatch.setenv("AWS_PROFILE", "does-not-exist")
    result = _by_name(health.run(wait_s=600))["dynamodb"]
    assert (result.ok, result.fatal, result.detail) == (False, True, "ProfileNotFound")
    assert clock.slept == []


@pytest.mark.parametrize("body", [{"data": {"plan": None, "usage": None}}, {"data": None}, []])
def test_cmc_extra_fields_are_optional(aws_ready, cmc, body):
    cmc.replies.append((200, {}, body))
    result = _by_name(health.run())["cmc"]
    assert (result.ok, result.detail) == (True, "key valid")


def test_cli_json_and_exit_code(aws_ready, cmc):
    cmc.replies.append(CMC_OK)
    result = CliRunner().invoke(cli, ["health"])
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["ok"] is True
    assert set(report["checks"]) == {"dynamodb", "cmc"}

    cmc.replies.append((401, {}))
    result = CliRunner().invoke(cli, ["health", "--format", "telegram"])
    assert result.exit_code == 1
    lines = result.stdout.strip().splitlines()
    assert lines == ["Health: NOT READY (1/2 ok)", "cmc: HTTP 401"]


def _closed_port_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}/v1/key/info"


@pytest.mark.parametrize("fmt", ["json", "telegram"])
@pytest.mark.parametrize(
    "scenario", ["ok", "cmc_401", "cmc_503", "cmc_unreachable", "dynamodb_missing"]
)
def test_keys_never_leak(aws_ready, cmc, monkeypatch, scenario, fmt):
    if scenario == "ok":
        cmc.replies.append(CMC_OK)
    elif scenario == "cmc_401":
        cmc.replies.append((401, {}, {"status": {"error_message": "bad key"}}))
    elif scenario == "cmc_503":
        cmc.replies.extend([(503, {})] * 4)
    elif scenario == "cmc_unreachable":
        monkeypatch.setattr(health, "CMC_KEY_INFO_URL", _closed_port_url())
        net._sessions["cmc"] = net.Session("cmc", HttpSettings(retries=0))
    else:
        boto3.client("dynamodb", region_name="us-east-1").delete_table(TableName="sentinel-real")
    monkeypatch.setenv("SENTINEL_LOG_LEVEL", "DEBUG")

    result = CliRunner().invoke(cli, ["health", "--format", fmt])

    everything = result.stdout + result.stderr
    assert result.stdout.strip()
    assert CMC_KEY not in everything


@pytest.mark.live
def test_live_instance_is_ready():
    """Real AWS and APIs; run under aws-vault with SENTINEL_KEYS set: pytest -m live."""
    results = health.run()
    assert all(r.ok for r in results), [(r.name, r.detail) for r in results]
