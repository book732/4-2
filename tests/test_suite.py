"""Verify native ZIP staging without executing the fixture payloads."""

import importlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
import zipfile


def _load_suite():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    try:
        return importlib.import_module("run_suite")
    finally:
        sys.path.pop(0)


def _test_archive_stages_only_native_entry():
    _module = _load_suite()
    with tempfile.TemporaryDirectory() as _temporary:
        _root = Path(_temporary)
        _binary, _architecture = _module._select_binary(_root)
        _header = b"\x7fELF\x02\x01" + b"\0" * 12 + (62 if _architecture == "x86_64" else 183).to_bytes(2, "little")
        _archive = _root / "test.zip"
        with zipfile.ZipFile(_archive, "w") as _package:
            _package.writestr(_binary.name, _header)
            _package.writestr("../../outside", b"not extracted")
            _package.writestr("__MACOSX/metadata", b"not extracted")
        _module._prepare_binary(_root, _archive)
        assert _binary.read_bytes() == _header
        assert _binary.stat().st_mode & stat.S_IXUSR
        assert sorted(_path.relative_to(_root).as_posix() for _path in _root.rglob("*") if _path.is_file()) == ["bin/" + _binary.name, "test.zip"]


def _test_missing_archive_is_explicit():
    _module = _load_suite()
    with tempfile.TemporaryDirectory() as _temporary:
        with unittest.TestCase().assertRaises(FileNotFoundError):
            _module._prepare_binary(Path(_temporary), None)


def _test_invalid_binary_is_not_overwritten():
    _module = _load_suite()
    with tempfile.TemporaryDirectory() as _temporary:
        _root = Path(_temporary)
        _binary, _architecture = _module._select_binary(_root)
        _binary.parent.mkdir()
        _binary.write_bytes(b"existing-invalid-file")
        with unittest.TestCase().assertRaises(ValueError):
            _module._prepare_binary(_root, None)
        assert _binary.read_bytes() == b"existing-invalid-file"


def _test_case_rejects_collector_failure():
    _module = _load_suite()
    with tempfile.TemporaryDirectory() as _temporary:
        _root = Path(_temporary)
        (_root / "metadata.json").write_text(json.dumps({"samples": 10, "manual_stop": False,
                                                        "monitor_returncode": 1, "elapsed_seconds": 2}))
        (_root / "app.log").write_text("Agent READY\nWATCHDOG: INITIATING EMERGENCY ABORT (SIGTERM)\n")
        _result = _module._verify_case(_root, "cpu-before")
        assert not _result["passed"]
        assert "관제 수집기 실패" in _result["errors"]


def _main():
    _suite = unittest.TestSuite(unittest.FunctionTestCase(_test) for _test in
                                (_test_archive_stages_only_native_entry, _test_missing_archive_is_explicit,
                                 _test_invalid_binary_is_not_overwritten, _test_case_rejects_collector_failure))
    return 0 if unittest.TextTestRunner(verbosity=2).run(_suite).wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(_main())
