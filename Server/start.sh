#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

prompt_setting() {
    local name="$1" label="$2" default="${3:-}" value
    if [[ -n "${!name:-}" ]]; then
        return
    fi
    if [[ ! -t 0 ]]; then
        printf '请设置 %s 后重新运行。\n' "$name" >&2
        exit 1
    fi
    if [[ -n "$default" ]]; then
        read -r -p "$label [$default] " value
        value="${value:-$default}"
    else
        read -r -p "$label" value
    fi
    if [[ -z "$value" ]]; then
        printf '%s 不能为空。\n' "$name" >&2
        exit 1
    fi
    export "$name=$value"
}

config="${IAP_CONFIG:-config.json}"
if [[ ! -r "$config" ]]; then
    printf '找不到配置 %s，请检查配置文件路径并填写应用信息。\n' "$config" >&2
    exit 1
fi

prompt_setting IAP_PRIVATE_KEY_PATH "内购 .p8 私钥路径" "$PWD/certs/SubscriptionKey_82VR5M9T64.p8"
prompt_setting IAP_ROOT_CERT_PATHS "Apple 根证书路径，多个路径用冒号分隔" "$PWD/certs/AppleRootCA-G3.cer"
prompt_setting IAP_KEY_ID "内购 Key ID " "82VR5M9T64"
prompt_setting IAP_ISSUER_ID "App Store Connect Issuer ID " "b7ac8ae5-1b3b-44a0-b553-a7b0acfd0b04"

if [[ ! -r "$IAP_PRIVATE_KEY_PATH" ]]; then
    printf '无法读取 IAP_PRIVATE_KEY_PATH 指定的私钥。\n' >&2
    exit 1
fi
IFS=: read -r -a cert_paths <<< "$IAP_ROOT_CERT_PATHS"
for cert in "${cert_paths[@]}"; do
    if [[ ! -r "$cert" ]]; then
        printf '无法读取 Apple 根证书 %s。\n' "$cert" >&2
        exit 1
    fi
done

if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import app' >/dev/null 2>&1; then
    .venv/bin/python -m pip install -r requirements.txt
fi

mkdir -p certs
if [[ ! -e certs/admin-token.txt ]]; then
    (umask 077; set -o noclobber; openssl rand -hex 32 > certs/admin-token.txt)
fi

exec .venv/bin/python -m flask --app app run --host 127.0.0.1 --port "${PORT:-5000}"
