"""DeepSeek 调用封装（OpenAI 兼容接口）。

约定：
- key 只从环境变量读，永远不落盘、不进日志；
- 默认 temperature=0，评测要的是可复现，不是文采；
- 记录每次调用的 token 与耗时，成本必须能被测量。
"""
from __future__ import annotations

import os
import time

import httpx

DEFAULT_BASE = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self) -> None:
        self.base = os.environ.get("DEEPSEEK_BASE", DEFAULT_BASE).rstrip("/")
        self.key = os.environ.get("DEEPSEEK_API_KEY", "")
        self.model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL)
        if not self.key:
            raise LLMError("未设置 DEEPSEEK_API_KEY 环境变量")
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.calls = 0

    def chat(self, system: str, user: str, temperature: float = 0.0,
             max_tokens: int = 800) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        last_error = ""
        for attempt in range(3):
            try:
                resp = httpx.post(
                    f"{self.base}/chat/completions",
                    headers={"Authorization": f"Bearer {self.key}"},
                    json=payload,
                    timeout=120.0,
                )
                if resp.status_code != 200:
                    last_error = f"{resp.status_code} {resp.text[:200]}"
                    time.sleep(1.5 * (attempt + 1))
                    continue
                data = resp.json()
                usage = data.get("usage") or {}
                self.prompt_tokens += usage.get("prompt_tokens", 0)
                self.completion_tokens += usage.get("completion_tokens", 0)
                self.calls += 1
                return data["choices"][0]["message"]["content"].strip()
            except Exception as exc:  # 网络抖动重试
                last_error = f"{type(exc).__name__}: {exc}"
                time.sleep(1.5 * (attempt + 1))
        raise LLMError(f"调用失败：{last_error}")

    def usage(self) -> dict:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
        }
