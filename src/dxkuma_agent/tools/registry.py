"""工具清单与可见性。"""

from __future__ import annotations

from dataclasses import dataclass

from dxkuma_agent.runner.state import EXEMPT_TOOLS, LAYER2_ALLOWED


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    exempt: bool = False
    layer2: bool = False


_PLATFORM = {
    "reply": "按 chat_id 发送一条消息，可带引用",
    "react": "给某条消息点表情回应",
    "poke": "戳一戳某人",
    "send_sticker": "发送贴纸",
    "send_voice": "发送语音（TTS）",
    "send_file": "发送文件",
    "send_typing": "发送输入中状态",
    "self_recall": "撤回自己已发消息",
    "edit": "编辑自己已发消息",
    "like_profile": "点赞用户主页",
}

_MEMORY = {
    "commit_memory": "把本轮信息写成记忆记录（收尾必须调用）",
    "search_memory": "按需检索长期记忆",
    "search_stickers": "检索习得贴纸",
    "update_profile": "当轮修正画像（可变尾部）",
    "lookup_relation": "查询两人关系边",
    "inject_skills": "按需展开技能",
    "list_resources": "列静态资源目录",
}

_AGENCY = {
    "delegate_task": "派发后台深挖任务",
    "cancel_delegate_task": "中断后台任务",
    "register_callback": "登记定时提醒",
    "cancel_callback": "取消提醒",
    "note_pending_intent": "记一条意图",
}

_ALL = {**_PLATFORM, **_MEMORY, **_AGENCY}
TOOLS = {
    name: ToolSpec(
        name=name,
        description=desc,
        exempt=name in EXEMPT_TOOLS,
        layer2=name in LAYER2_ALLOWED,
    )
    for name, desc in _ALL.items()
}


def visible_for_layer2() -> set[str]:
    return {n for n, t in TOOLS.items() if t.layer2}
