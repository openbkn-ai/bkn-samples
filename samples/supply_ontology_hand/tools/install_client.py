"""Reuse openbkn call inside one supply-chain hook process."""
import atexit
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import quote, urlsplit

try:
    from installer import sample_logging
except ImportError:
    sample_logging = None


@lru_cache(maxsize=1)
def _supports_batch():
    # Older Studio images ship the single-call CLI. Probe before sending any writes.
    help_text = subprocess.run(["openbkn", "call", "--help"], capture_output=True, text=True)
    return help_text.returncode == 0 and "--batch" in help_text.stdout and "--timeout" in help_text.stdout


@lru_cache(maxsize=2)
def _start(timeout):
    args = ["openbkn", "call", "--batch"]
    if timeout:
        args.extend(["--timeout", str(timeout)])
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def close():
        try:
            proc.stdin.close()
            proc.wait(timeout=3)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait()
        finally:
            proc.stdout.close()

    atexit.register(close)
    return proc


def _request(args):
    """Translate only the existing installation calls with known wire formats."""
    if args[:1] == ["call"] and len(args) in (4, 6) and args[2] == "-X":
        request = {"url": args[1], "method": args[3]}
        if len(args) == 6:
            if args[4] != "-d":
                return None
            request["data"] = args[5]
        return request
    if args[:2] == ["bkn", "object-type"] and len(args) >= 5:
        kn, obj = (quote(value, safe="") for value in args[3:5])
        url = f"/api/bkn-backend/v1/knowledge-networks/{kn}/object-types/{obj}"
        if args[2] == "get" and len(args) == 5:
            return {"url": url, "method": "GET"}
        if args[2] == "update" and len(args) == 7 and args[5] == "--body-file":
            return {"url": url, "method": "PUT", "data": Path(args[6]).read_text(encoding="utf-8")}
    if len(args) == 5 and args[:3] in (["tool", "enable", "--toolbox"], ["tool", "disable", "--toolbox"]):
        box = quote(args[3], safe="")
        status = "enabled" if args[1] == "enable" else "disabled"
        return {"url": f"/api/agent-operator-integration/v1/tool-box/{box}/tools/status",
                "method": "POST", "data": json.dumps([{"tool_id": args[4], "status": status}])}
    return None


def execute_cli(argv, **kwargs):
    if argv[:2] != ["openbkn", "--json"] or os.getenv("BKN_SAMPLE_PHASE") not in ("platform-install", "platform-verify"):
        return subprocess.run(argv, **kwargs)
    request = _request(argv[2:])
    if request is None or not _supports_batch():
        return subprocess.run(argv, **kwargs)
    # Action creation can include a synchronous trial with a 55-second backend budget.
    trial = request["method"] == "POST" and urlsplit(request["url"]).path.endswith("/action-types")
    worker = _start(90 if trial else None)
    # Never replay an uncertain write after a pipe failure.
    worker.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
    worker.stdin.flush()
    line = worker.stdout.readline()
    if not line:
        raise RuntimeError("OpenBKN batch stopped before returning a result")
    reply = json.loads(line)
    status = reply["status"]
    body = reply.get("body", "")
    if not 200 <= status < 300:
        error = reply.get("error") or f"HTTP {status}: {body}"
        return subprocess.CompletedProcess(argv, 1, body, error)
    return subprocess.CompletedProcess(argv, 0, body, "")


def run_sample_command(argv, **kwargs):
    if sample_logging is None:
        return execute_cli(argv, **kwargs)
    if hasattr(sample_logging, "run_with_executor"):
        return sample_logging.run_with_executor(execute_cli, argv, **kwargs)
    return sample_logging.run(argv, **kwargs)
