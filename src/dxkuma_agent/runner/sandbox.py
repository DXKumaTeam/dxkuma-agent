"""沙盒配置的 fail-closed 校验（不探测平台）。"""

from __future__ import annotations

from typing import Any


class SandboxConfigError(ValueError):
    pass


def issues(sandbox: dict[str, Any]) -> list[str]:
    if not sandbox.get("enabled"):
        return ["sandbox.disabled：命令将无沙盒执行"]
    out = []
    if not sandbox.get("failIfUnavailable"):
        out.append("sandbox.failIfUnavailable=false：沙盒不可用时会退到无沙盒")
    network = sandbox.get("network") or {}
    if not network.get("allow"):
        out.append("sandbox.network.allow 为空：没有网络白名单")
    if network and not network.get("strictAllowlist"):
        out.append("sandbox.network.strictAllowlist 未开")
    return out


def enforce(sandbox: dict[str, Any]) -> list[str]:
    found = issues(sandbox)
    if sandbox.get("enabled") and sandbox.get("failIfUnavailable") and found:
        raise SandboxConfigError("; ".join(found))
    return found
