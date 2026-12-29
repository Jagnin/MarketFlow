"""Read only explicitly authorized profiles. A broken optional profile stays disabled."""

import re
from collections.abc import Mapping
from decimal import Decimal

from .catalog import IDS, Provider, ProviderId

KIMI = "https://api.moonshot.cn/v1"
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+/-]{0,127}")
KEY = re.compile(r"[!-~]{1,512}")


def endpoint(value: str, local: bool) -> str:
    # Only these canonical forms can reach the HTTP client. Never accept credentials,
    # query strings, private paths or arbitrary ports from the settings UI.
    url = value.removesuffix("/")
    if local:
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/v1", url)
        return url if match and int(match[1]) <= 65535 else ""
    match = re.fullmatch(r"https://([a-zA-Z0-9.-]{3,253})/v1", url)
    if not match:
        return ""
    host = match[1].lower()
    labels = host.split(".")
    if len(labels) < 2 or not all(HOST_LABEL.fullmatch(label) for label in labels):
        return ""
    if not re.fullmatch(r"[a-z]{2,63}", labels[-1]) or labels[-1] in ("localhost", "local"):
        return ""
    return f"https://{host}/v1"


def rate(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", value):
        return 0
    return int(Decimal(value) * 100)


def profile(name: ProviderId, env: Mapping[str, str | None], authorized: bool) -> Provider:
    local = name == "local"
    if not authorized:
        return Provider(name, "", "", problem="未在本机配置中授权此供应商。")

    def read(option: str) -> str:
        return (env.get(f"{name.upper()}_{option}") or "").strip()

    url = KIMI if name == "kimi" else endpoint(read("BASE_URL"), local)
    model = read("MODEL")
    key = "" if local else read("API_KEY")
    inputs = 0 if local else rate(read("INPUT_RATE"))
    outputs = 0 if local else rate(read("OUTPUT_RATE"))
    problem = ""
    if not url:
        problem = (
            "请核对本机服务地址和端口。" if local else "请设置 https://域名/v1 格式的服务地址。"
        )
    elif (
        not MODEL.fullmatch(model)
        or ".." in model
        or "//" in model
        or model.lower().startswith(("sk-", "ghp_", "github_pat_"))
        or re.match(r"^[A-Za-z]:/", model)
    ):
        problem = "请核对模型标识，不能填写路径或密钥。"
    elif not local and not KEY.fullmatch(key):
        problem = "请在本机配置有效的独立密钥。"
    elif not local and not (inputs and outputs):
        problem = "请填写输入和输出单价，须为正数，最多两位小数。"
    if problem:
        return Provider(name, "", "", problem=problem)
    # Avoid exposing a credential pasted into a field shown in the browser.
    for field in ("DEEPSEEK_API_KEY", "KIMI_API_KEY", "COMPATIBLE_API_KEY"):
        secret = (env.get(field) or "").strip().casefold()
        if secret and (
            secret == model.casefold()
            or (len(secret) >= 8 and secret in (model + " " + url).casefold())
        ):
            return Provider(name, "", "", problem="请核对模型标识和地址，勿填入密钥。")
    return Provider(name, model, url, inputs, outputs, key)


def load_profiles(env: Mapping[str, str | None]) -> tuple[ProviderId, str, tuple[Provider, ...]]:
    mode = env.get("MARKETFLOW_GENERATOR", "mock")
    allowed = {
        item.strip() for item in (env.get("MARKETFLOW_PROVIDERS") or "").split(",") if item.strip()
    }
    if mode not in IDS or not allowed.issubset(IDS):
        raise ValueError("请核对 MARKETFLOW_GENERATOR 和 MARKETFLOW_PROVIDERS 中的供应商标识。")
    allowed.add(mode)
    key = (env.get("DEEPSEEK_API_KEY") or "").strip() if "deepseek" in allowed else ""
    if key and not KEY.fullmatch(key):
        raise ValueError("DeepSeek 密钥格式有误，请检查本机配置。")
    profiles = tuple(
        profile(name, env, name in allowed) for name in ("kimi", "compatible", "local")
    )
    return mode, key, profiles
