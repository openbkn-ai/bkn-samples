"""Regression checks for the three supply-chain installation loops."""
import io
import json
from types import SimpleNamespace

import pytest

import install_client
import register_native_function_toolbox as toolbox
from bind_kn_resources import run_bind


def test_resource_index_pages_once_and_falls_back_on_ambiguity():
    calls = []

    def command(argv):
        calls.append(argv[3])
        if argv[3] == "find":
            assert argv[argv.index("--name") + 1] == "dup"
            return '[{"name":"dup","id":"exact"}]'
        offset = int(argv[-1])
        entries = [
            {"id": "a", "name": "public.a"}, {"id": "x", "name": "dup"},
            {"id": "b", "source_identifier": "b"}, {"id": "y", "name": "dup"},
        ]
        return json.dumps({"entries": entries[offset:offset + 2], "total_count": len(entries)})

    report = run_bind({"openbkn": {"kn_id": "kn"}, "vega": {"catalog_id": "cat"}},
                      {"objects": [{"object_type_id": t, "table": t} for t in ["a", "b", "dup"]]},
                      dry_run=True, run_cmd=command)
    assert [row["resource_id"] for row in report["bound"]] == ["a", "b", "exact"]
    assert calls == ["list", "list", "find"]


def test_tool_snapshot_used_for_create_update_and_retirement(monkeypatch):
    calls = []

    def call(args):
        calls.append(args)
        if args[:2] == ["toolbox", "list"]:
            return {"data": [{"box_name": "test", "box_id": "box", "status": "published"}]}
        if args[:2] == ["tool", "list"]:
            return {"tools": [{"name": n, "tool_id": n, "status": "enabled"} for n in ["keep", "old"]]}
        return {"success_ids": ["added"]}

    monkeypatch.setattr(toolbox, "_call", call)
    monkeypatch.setattr(toolbox, "_tool_inputs", lambda: {
        n: dict(name=n, description=n, code="") for n in ["keep", "new"]})
    monkeypatch.setattr(toolbox, "_use_rule", lambda _: "")
    monkeypatch.delenv("BKN_SAMPLE_RECEIPT", raising=False)
    report = toolbox.run(box_name="test", apply=True)
    assert report["tool_ids"] == {"keep": "keep", "new": "added"}
    assert sum(a[:2] == ["tool", "list"] for a in calls) == 1
    assert ["tool", "disable", "--toolbox", "box", "old"] in calls


def test_stage_reuses_worker_and_never_replays_uncertain_write(monkeypatch):
    worker = SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO(
        '{"status":200,"body":"{}"}\n{"status":404,"body":"missing"}\n'))
    monkeypatch.setenv("BKN_SAMPLE_PHASE", "platform-install")
    monkeypatch.setattr(install_client, "_supports_batch", lambda: True)
    monkeypatch.setattr(install_client, "_start", lambda timeout: worker)
    args = ["openbkn", "--json", "call", "/api/test", "-X", "POST"]
    assert install_client.execute_cli(args).stdout == "{}"
    assert install_client.execute_cli(args).stderr == "HTTP 404: missing"
    with pytest.raises(RuntimeError, match="stopped"):
        install_client.execute_cli(args)
    assert len(worker.stdin.getvalue().splitlines()) == 3


def test_verification_batches_reads_and_only_extends_action_creation(monkeypatch):
    starts = []
    def start(timeout):
        starts.append(timeout)
        return SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO('{"status":200,"body":"{}"}\n'))

    monkeypatch.setattr(install_client, "_start", start)
    monkeypatch.setattr(install_client, "_supports_batch", lambda: True)
    monkeypatch.setenv("BKN_SAMPLE_PHASE", "platform-verify")
    path = "/api/bkn-backend/v1/knowledge-networks/test/action-types"
    install_client.execute_cli(["openbkn", "--json", "call", path, "-X", "GET"])
    monkeypatch.setenv("BKN_SAMPLE_PHASE", "platform-install")
    install_client.execute_cli(["openbkn", "--json", "call", path, "-X", "POST", "-d", "{}"])
    overwrite = path + "?import_mode=overwrite"
    install_client.execute_cli(["openbkn", "--json", "call", overwrite, "-X", "POST", "-d", "{}"])
    install_client.execute_cli(["openbkn", "--json", "call", overwrite, "-X", "GET"])
    assert starts == [None, 90, 90, None]


def test_older_cli_and_typed_queries_keep_the_original_command(monkeypatch):
    calls = []
    monkeypatch.setenv("BKN_SAMPLE_PHASE", "platform-install")
    monkeypatch.setattr(install_client, "_supports_batch", lambda: False)
    monkeypatch.setattr(install_client.subprocess, "run", lambda argv, **kw: calls.append(argv))
    commands = [["openbkn", "--json", "call", "/api/x", "-X", "PUT", "-d", "{}"],
                ["openbkn", "--json", "bkn", "object-type", "query", "kn", "id", "--body", "{}"]]
    for argv in commands:
        install_client.execute_cli(argv)
    assert calls == commands
