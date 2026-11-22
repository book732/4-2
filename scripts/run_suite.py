"""Prepare the native binary, run six comparisons, and persist verified results."""

import argparse
import datetime
import fcntl
import json
from pathlib import Path
import stat
import subprocess
import sys
import zipfile

from run_case import _run_case, _select_binary


def _prepare_binary(_root, _archive):
    _binary, _architecture = _select_binary(_root)
    _data = None
    if not _binary.exists():
        if _archive is None:
            raise FileNotFoundError("agent-app-leak.zip을 Mac 다운로드 폴더 또는 프로젝트 bin/에 넣고 다시 실행하세요.")
        with zipfile.ZipFile(_archive) as _package:
            _data = _package.read(_binary.name)
        _header = _data[:20]
    else:
        with _binary.open("rb") as _input:
            _header = _input.read(20)
    _machine = 62 if _architecture == "x86_64" else 183
    if len(_header) < 20 or _header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(_header[18:20], "little") != _machine:
        raise ValueError(f"현재 Linux 아키텍처와 일치하는 ELF 실행 파일이 아닙니다: {_binary.name}")
    if _data is not None:
        _binary.parent.mkdir(exist_ok=True)
        with _binary.open("xb") as _output:
            _output.write(_data)
    _binary.chmod(_binary.stat().st_mode | stat.S_IXUSR)
    print(f"실행 파일 준비: {_binary.name} ({_architecture})", flush=True)


def _verify_case(_directory, _label):
    _metadata = json.loads((_directory / "metadata.json").read_text(encoding="utf-8"))
    _log = (_directory / "app.log").read_text(encoding="utf-8", errors="replace")
    _markers = {
        "oom-before": ("MemoryGuard", "SELF-TERMINATED (Memory Limit Exceeded)"),
        "oom-after": ("MEMORY RECOVERED (Cache Cleared)",),
        "cpu-before": ("WATCHDOG: INITIATING EMERGENCY ABORT (SIGTERM)",),
        "cpu-after": ("Starting cooldown",),
        "deadlock-before": ("WAITING for [Socket_Pool_B]", "WAITING for [Shared_Memory_A]", "BLOCKED"),
        "deadlock-after": ("All tasks completed",),
    }
    _errors = [f"메시지 미확인: {_marker}" for _marker in _markers[_label] if _marker not in _log]
    if "Agent READY" not in _log or _metadata.get("samples", 0) == 0:
        _errors.append("정상 기동 또는 관제 표본 미확인")
    if _metadata.get("monitor_returncode") != 0:
        _errors.append("관제 수집기 실패")
    _manual = _label not in ("oom-before", "cpu-before")
    if _metadata["manual_stop"] != _manual:
        _errors.append("예상한 자체 종료/관측 종료 방식과 다름")
    if _label == "deadlock-before" and "futex_do_wait" not in (_directory / "threads.txt").read_text():
        _errors.append("OS 스레드 락 대기 미확인")
    if _label in ("cpu-after", "deadlock-after") and "WATCHDOG:" in _log:
        _errors.append("변경 후 Watchdog 종료 관측")
    return {"label": _label, "directory": _directory.name, "passed": not _errors, "errors": _errors,
            "elapsed_seconds": _metadata["elapsed_seconds"], "max_rss_kib": _metadata.get("max_rss_kib"),
            "max_cpu_percent": _metadata.get("max_cpu_percent"), "manual_stop": _metadata["manual_stop"]}


def _save_summary(_directory, _summary):
    _temporary = _directory / "summary.json.tmp"
    _temporary.write_text(json.dumps(_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _temporary.replace(_directory / "summary.json")
    _lines = ["# 자동 실행 결과", "", f"상태: {_summary['status']}", "",
              "| 케이스 | 판정 | 경과 초 | 최대 RSS(KiB) | 최대 CPU(%) | 증거 |",
              "| --- | --- | --- | --- | --- | --- |"]
    for _result in _summary["cases"]:
        _lines.append(f"| {_result['label']} | {'통과' if _result['passed'] else '실패'} | {_result['elapsed_seconds']} | {_result['max_rss_kib']} | {_result['max_cpu_percent']} | [원본](../{_result['directory']}/metadata.json) |")
        _lines.extend(f"\n- {_result['label']}: {_error}" for _error in _result["errors"])
    if _summary.get("error"):
        _lines.extend(("", f"중단 원인: {_summary['error']}"))
    (_directory / "summary.md").write_text("\n".join(_lines) + "\n", encoding="utf-8")


def _run_suite():
    _root = Path(__file__).resolve().parents[1]
    (_root / ".runtime").mkdir(exist_ok=True)
    with (_root / ".runtime/auto-test.lock").open("a") as _lock:
        try:
            fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("이 프로젝트의 자동 테스트가 이미 실행 중입니다.", file=sys.stderr)
            return 1
        _directory = _root / "evidence" / ("suite-" + datetime.datetime.now().strftime("%Y%m%dT%H%M%S%f"))
        _directory.mkdir(parents=True)
        _summary = {"started_at": datetime.datetime.now().astimezone().isoformat(), "status": "실행 중", "cases": []}
        _save_summary(_directory, _summary)
        try:
            with (_directory / "unit-tests.log").open("w", encoding="utf-8") as _log:
                for _test in ("test_monitor.py", "test_run_case.py", "test_suite.py"):
                    _result = subprocess.run([sys.executable, str(_root / "tests" / _test)], capture_output=True, text=True)
                    _log.write(_result.stdout + _result.stderr)
                    _log.flush()
                    print(_result.stdout + _result.stderr, end="", flush=True)
                    _result.check_returncode()
            _archives = (_root / "bin/agent-app-leak.zip", _root / "agent-app-leak.zip", Path("/input/agent-app-leak.zip"))
            _prepare_binary(_root, next((_path for _path in _archives if _path.is_file()), None))
            _cases = (("oom-before", 256, 30, "false", 90, 1), ("oom-after", 512, 30, "false", 90, 1),
                      ("cpu-before", 512, 100, "false", 60, 0.1), ("cpu-after", 512, 30, "false", 60, 0.1),
                      ("deadlock-before", 512, 30, "true", 45, 1), ("deadlock-after", 512, 30, "false", 45, 1))
            for _index, (_label, _memory, _cpu, _threads, _seconds, _interval) in enumerate(_cases, 1):
                print(f"[{_index}/6] {_label} 실행 중", flush=True)
                _args = argparse.Namespace(label=_label, memory=_memory, cpu=_cpu, threads=_threads, seconds=_seconds, interval=_interval)
                _result = _verify_case(_run_case(_args), _label)
                _summary["cases"].append(_result)
                _save_summary(_directory, _summary)
                if not _result["passed"]:
                    raise RuntimeError(f"{_label} 검증 실패: {'; '.join(_result['errors'])}")
            _summary["status"] = "전체 통과"
        except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as _error:
            _summary.update(status="실패", error=str(_error))
        except KeyboardInterrupt:
            _summary.update(status="사용자 중단", error="완료된 케이스의 증거를 보존했습니다.")
        finally:
            _summary["ended_at"] = datetime.datetime.now().astimezone().isoformat()
            _save_summary(_directory, _summary)
            print(f"자동 실행 결과: {_directory / 'summary.md'}", flush=True)
        return 0 if _summary["status"] == "전체 통과" else 1


if __name__ == "__main__":
    sys.exit(_run_suite())
