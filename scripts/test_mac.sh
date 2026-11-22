#!/usr/bin/env bash

_main() {
    local _root _image _docker _archive _attempt _status
    local -a _mounts=()
    _root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)" || return 1
    _image=codissey-4-2-test
    _docker="$(command -v docker)" || _docker=/Applications/Docker.app/Contents/Resources/bin/docker
    if [[ ! -x $_docker ]]; then
        printf '%s\n' 'Docker Desktop을 먼저 설치하세요.' >&2
        return 1
    fi
    if ! "$_docker" info >/dev/null 2>&1 && [[ ${OSTYPE:-} == darwin* ]]; then
        open -g -a Docker || return
        printf '%s\n' 'Docker Desktop 준비를 기다립니다.'
        for ((_attempt=0; _attempt<60; _attempt++)); do
            "$_docker" info >/dev/null 2>&1 && break
            sleep 1
        done
    fi
    "$_docker" info >/dev/null 2>&1 || { printf '%s\n' 'Docker Desktop이 준비되지 않았습니다. 실행 상태를 확인하세요.' >&2; return 1; }
    _archive="$HOME/Downloads/agent-app-leak.zip"
    if [[ -f $_archive ]]; then
        _mounts+=(--mount "type=bind,src=$_archive,dst=/input/agent-app-leak.zip,readonly")
    fi
    "$_docker" build --build-arg "_UID=$(id -u)" --build-arg "_GID=$(id -g)" --tag "$_image" "$_root" || return
    "$_docker" run --rm --init --mount "type=bind,src=$_root,dst=/workspace" "${_mounts[@]}" "$_image" bash -c '
        _run() {
            case "${1:---all}" in
                --unit) python3 tests/test_monitor.py && python3 tests/test_run_case.py && python3 tests/test_suite.py ;;
                --all) source scripts/prepare.sh && python3 scripts/run_suite.py ;;
                *) source scripts/prepare.sh && python3 scripts/run_case.py "$@" ;;
            esac
        }
        _run "$@"
    ' _case "$@"
    _status=$?
    if [[ $# -eq 0 || ${1:-} == --all ]]; then
        printf '\nMac 결과 폴더: %s/evidence\n' "$_root"
    fi
    return "$_status"
}

_main "$@"
