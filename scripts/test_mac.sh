#!/usr/bin/env bash

_main() {
    local _root _image
    _root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)" || return 1
    _image=codissey-4-2-test
    if ! docker info >/dev/null 2>&1; then
        printf '%s\n' 'Docker Desktop을 설치하고 실행한 뒤 다시 시도하세요.' >&2
        return 1
    fi
    docker build --build-arg "_UID=$(id -u)" --build-arg "_GID=$(id -g)" --tag "$_image" "$_root" || return
    docker run --rm --init --mount "type=bind,src=$_root,dst=/workspace" "$_image" bash -c '
        _run() {
            if [[ $# -eq 0 ]]; then
                python3 tests/test_monitor.py && python3 tests/test_run_case.py
            else
                source scripts/prepare.sh || return
                python3 scripts/run_case.py "$@"
            fi
        }
        _run "$@"
    ' _case "$@"
}

_main "$@"
