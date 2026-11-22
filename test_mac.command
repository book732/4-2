#!/bin/bash

_main() {
    local _root _status _reply
    _root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || return 1
    bash "$_root/scripts/test_mac.sh" "$@"
    _status=$?
    printf '\n%s\n' "자동 실행 종료 코드: $_status"
    read -r -p 'Enter를 누르면 창을 닫을 수 있습니다. ' _reply
    return "$_status"
}

_main "$@"
