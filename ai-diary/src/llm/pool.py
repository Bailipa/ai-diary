"""LLM连接池 - 支持故障转移"""
import logging
import httpx
import asyncio
import json
from typing import AsyncIterator, Callable, Optional, Union
from .provider import LlmProvider
from .error_handler import is_quota_error, is_rate_limit_error, is_connection_error, is_retryable_error

logger = logging.getLogger("ai_diary.llm")


def _get_provider_attr(provider: Union[dict, LlmProvider], key: str, default=None):
    """兼容dict和LlmProvider的属性访问"""
    if isinstance(provider, dict):
        return provider.get(key, default)
    return getattr(provider, key, default)


class ConfirmationRequired(Exception):
    """工具调用需要用户确认"""

    def __init__(self, tool_name: str, arguments: dict):
        self.tool_name = tool_name
        self.arguments = arguments
        super().__init__(f"需要确认: {tool_name} {arguments}")


class LlmPool:
    """LLM连接池 + 故障转移"""

    def __init__(self, storage):
        self.storage = storage

    async def get_active_providers(self):
        """获取所有启用的Provider，按优先级排序"""
        return await self.storage.get_active_providers()

    async def _with_retry(self, func, *args, max_retries: int = 3, **kwargs):
        """带重试的调用（指数退避）"""
        last_error = None
        for attempt in range(max_retries):
            try:
                return await func(*args, **kwargs)
            except httpx.HTTPStatusError as e:
                if is_retryable_error(e) and attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    last_error = e
                    continue
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    last_error = e
                    continue
                raise
        raise last_error if last_error else Exception("所有重试均失败")

    async def _call_provider(self, provider, messages: list[dict], **options) -> str:
        """调用单个Provider，带重试机制"""
        return await self._with_retry(
            self._do_call_provider,
            provider, messages, **options
        )

    async def _do_call_provider(self, provider, messages: list[dict], **options) -> str:
        """实际执行API调用（无重试），返回content文本"""
        result = await self._do_call_provider_raw(provider, messages, **options)
        return result.get("content", None)

    async def _do_call_provider_raw(self, provider, messages: list[dict], **options) -> dict:
        """执行API调用，返回完整的message dict (含content和tool_calls)。"""
        base_url = _get_provider_attr(provider, "base_url")
        api_key = _get_provider_attr(provider, "api_key")
        model = _get_provider_attr(provider, "model")
        name = _get_provider_attr(provider, "name", "unknown")

        url = f"{base_url}/chat/completions"
        logger.debug("Calling %s (%s)", name, model)
        async with httpx.AsyncClient() as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    **options
                },
                timeout=httpx.Timeout(30.0, connect=10.0)
            )
            if response.status_code >= 400:
                try:
                    error_body = response.json()
                    error_msg = error_body.get("error", {}).get("message", response.text[:300])
                except Exception:
                    error_msg = response.text[:300]
                raise httpx.HTTPStatusError(
                    f"HTTP {response.status_code} ({url}): {error_msg}",
                    request=response.request,
                    response=response
                )
            try:
                body = response.json()
                message = body["choices"][0]["message"]
                raw_tool_calls = message.get("tool_calls") or []
                tool_calls = []
                for tc in raw_tool_calls:
                    tool_calls.append({
                        "id": tc["id"],
                        "function": {
                            "name": tc["function"]["name"],
                            "arguments": tc["function"]["arguments"],
                        }
                    })
                return {
                    "content": message.get("content"),
                    "tool_calls": tool_calls if tool_calls else None,
                }
            except (KeyError, json.JSONDecodeError) as e:
                raise Exception(
                    f"Provider {name} 返回了非预期的响应格式: {response.text[:200]}"
                ) from e

    async def chat(self, messages: list[dict], **options) -> str:
        """发送聊天请求，失败自动切换Provider。返回纯文本。"""
        providers = await self.get_active_providers()
        errors = []

        for provider in providers:
            quota = _get_provider_attr(provider, "quota_remaining")
            if quota is not None and quota <= 0:
                continue

            try:
                result = await self._call_provider(provider, messages, **options)
                provider_id = _get_provider_attr(provider, "id")
                name = _get_provider_attr(provider, "name", "unknown")
                await self.storage.mark_provider_success(provider_id)
                logger.info("Provider %s succeeded", name)
                return result
            except Exception as e:
                name = _get_provider_attr(provider, "name", "unknown")
                logger.warning("Provider %s failed, failover: %s", name, e)
                errors.append(f"[{name}] {e}")
                await self._handle_provider_error(provider, e)
                continue

        error_summary = "; ".join(errors) if errors else "没有可用的Provider"
        raise Exception(f"所有Provider均失败: {error_summary}")

    async def chat_with_tool_loop(
        self,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable,
        max_turns: int = 5,
        **options,
    ) -> str:
        """带工具调用的多轮对话循环。

        参数:
            messages: 消息列表（含 system + history + user）
            tools: OpenAI function definitions
            execute_tool: async (tool_name, arguments) -> dict, 返回 {"ok": True/False, ...}
            max_turns: 最大工具调用轮数

        返回:
            最终LLM回复文本（含工具执行结果后的综合回复）
        """
        providers = await self.get_active_providers()
        errors = []
        messages = list(messages)

        for provider in providers:
            quota = _get_provider_attr(provider, "quota_remaining")
            if quota is not None and quota <= 0:
                continue

            try:
                return await self._chat_with_tool_loop_single(
                    provider, messages, tools, execute_tool, max_turns, **options
                )
            except ConfirmationRequired:
                raise
            except Exception as e:
                name = _get_provider_attr(provider, "name", "unknown")
                logger.warning("Provider %s tool loop failed: %s", name, e)
                errors.append(f"[{name}] {e}")
                await self._handle_provider_error(provider, e)
                continue

        error_summary = "; ".join(errors) if errors else "没有可用的Provider"
        raise Exception(f"所有Provider均失败: {error_summary}")

    async def stream_chat_with_tool_loop(
        self,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable,
        max_turns: int = 5,
        **options,
    ) -> AsyncIterator[dict]:
        """流式聊天，带工具调用处理。
        Yields: {"type": "text", "content": "..."} 或 {"type": "tool", "name": "...", "args": {...}}"""
        providers = await self.get_active_providers()
        errors = []
        messages = list(messages)

        for provider in providers:
            quota = _get_provider_attr(provider, "quota_remaining")
            if quota is not None and quota <= 0:
                continue

            try:
                for turn in range(max_turns):
                    tool_calls_this_turn = None

                    async for event in self._stream_provider_full(
                        provider, messages, tools=tools, **options
                    ):
                        if event["type"] == "text":
                            yield event
                        elif event["type"] == "thinking":
                            yield event
                        elif event["type"] == "tool_calls":
                            tool_calls_this_turn = event["calls"]

                    if not tool_calls_this_turn:
                        provider_id = _get_provider_attr(provider, "id")
                        await self.storage.mark_provider_success(provider_id)
                        logger.info("Provider %s succeeded (stream turn %d)",
                                     _get_provider_attr(provider, "name", "unknown"), turn)
                        return

                    messages.append({
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["function"]["name"],
                                    "arguments": json.dumps(tc["function"]["arguments"], ensure_ascii=False)
                                    if isinstance(tc["function"]["arguments"], dict)
                                    else tc["function"]["arguments"],
                                },
                            }
                            for tc in tool_calls_this_turn
                        ],
                    })

                    for tc in tool_calls_this_turn:
                        tool_name = tc["function"]["name"]
                        arguments = tc["function"]["arguments"]
                        try:
                            tool_result = await execute_tool(tool_name, arguments)
                        except ConfirmationRequired:
                            raise
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(tool_result, ensure_ascii=False),
                        })
                        yield {"type": "tool", "name": tool_name, "args": arguments}

                provider_id = _get_provider_attr(provider, "id")
                await self.storage.mark_provider_success(provider_id)

                has_text = False
                async for event in self._stream_provider_full(provider, messages, **options):
                    if event["type"] == "text":
                        has_text = True
                        yield event
                    elif event["type"] == "thinking":
                        yield event

                if not has_text:
                    fallback = await self._with_retry(
                        self._do_call_provider_raw,
                        provider, messages, **options
                    )
                    content = fallback.get("content")
                    if content:
                        yield {"type": "text", "content": content}
                return

            except ConfirmationRequired:
                raise
            except Exception as e:
                name = _get_provider_attr(provider, "name", "unknown")
                logger.warning("Provider %s stream tool loop failed: %s", name, e)
                try:
                    result = await self._chat_with_tool_loop_single(
                        provider, messages, tools, execute_tool, max_turns, **options
                    )
                    if result:
                        yield {"type": "text", "content": result}
                        provider_id = _get_provider_attr(provider, "id")
                        await self.storage.mark_provider_success(provider_id)
                        return
                except ConfirmationRequired:
                    raise
                except Exception as fallback_err:
                    logger.debug("Fallback tool loop also failed: %s", fallback_err)
                errors.append(f"[{name}] {e}")
                await self._handle_provider_error(provider, e)
                continue

        error_summary = "; ".join(errors) if errors else "没有可用的Provider"
        raise Exception(f"所有Provider均失败: {error_summary}")

    async def _chat_with_tool_loop_single(
        self,
        provider,
        messages: list[dict],
        tools: list[dict],
        execute_tool: Callable,
        max_turns: int,
        **options,
    ) -> str:
        """单个Provider上的工具调用循环。"""
        name = _get_provider_attr(provider, "name", "unknown")

        for turn in range(max_turns):
            result = await self._with_retry(
                self._do_call_provider_raw,
                provider, messages,
                tools=tools,
                **options
            )

            if result.get("content") and not result.get("tool_calls"):
                provider_id = _get_provider_attr(provider, "id")
                await self.storage.mark_provider_success(provider_id)
                logger.info("Provider %s succeeded (turn %d)", name, turn)
                return result["content"]

            tool_calls = result.get("tool_calls", [])
            if not tool_calls:
                if result.get("content"):
                    provider_id = _get_provider_attr(provider, "id")
                    await self.storage.mark_provider_success(provider_id)
                    return result["content"]
                return ""

            messages.append({
                "role": "assistant",
                "content": result.get("content"),
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["function"]["name"],
                            "arguments": json.dumps(tc["function"]["arguments"], ensure_ascii=False)
                            if isinstance(tc["function"]["arguments"], dict)
                            else tc["function"]["arguments"],
                        },
                    }
                    for tc in tool_calls
                ],
            })

            for tc in tool_calls:
                tool_name = tc["function"]["name"]
                try:
                    arguments = tc["function"]["arguments"]
                    if isinstance(arguments, str):
                        arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {}
                tool_result = await execute_tool(tool_name, arguments)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(tool_result, ensure_ascii=False),
                })

        provider_id = _get_provider_attr(provider, "id")
        await self.storage.mark_provider_success(provider_id)
        logger.info("Provider %s succeeded (max turns reached)", name)

        final_result = await self._with_retry(
            self._do_call_provider_raw,
            provider, messages,
            **options
        )
        return final_result.get("content", "")

    async def stream_chat(self, messages: list[dict], **options) -> AsyncIterator[str]:
        """流式聊天请求，失败自动切换Provider"""
        options = {**options, "stream": True}
        providers = await self.get_active_providers()
        errors = []

        for provider in providers:
            quota = _get_provider_attr(provider, "quota_remaining")
            if quota is not None and quota <= 0:
                continue

            try:
                async for chunk in self._stream_provider(provider, messages, **options):
                    yield chunk
                provider_id = _get_provider_attr(provider, "id")
                await self.storage.mark_provider_success(provider_id)
                return
            except Exception as e:
                name = _get_provider_attr(provider, "name", "unknown")
                errors.append(f"[{name}] {e}")
                await self._handle_provider_error(provider, e)
                continue

        error_summary = "; ".join(errors) if errors else "没有可用的Provider"
        raise Exception(f"所有Provider均失败: {error_summary}")

    async def _stream_provider(self, provider, messages: list[dict], **options) -> AsyncIterator[str]:
        """调用单个Provider（流式），仅返回文本。"""
        async for event in self._stream_provider_full(provider, messages, **options):
            if event["type"] == "text":
                yield event["content"]

    async def _stream_provider_full(self, provider, messages: list[dict], **options) -> AsyncIterator[dict]:
        """调用单个Provider（流式），返回完整事件（文本和工具调用）。"""
        base_url = _get_provider_attr(provider, "base_url")
        api_key = _get_provider_attr(provider, "api_key")
        model = _get_provider_attr(provider, "model")

        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "messages": messages,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    **options,
                },
                timeout=httpx.Timeout(60.0, connect=10.0)
            ) as response:
                response.raise_for_status()
                pending = {}
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if "choices" not in chunk or not chunk["choices"]:
                        continue
                    delta = chunk["choices"][0].get("delta", {})

                    content = delta.get("content")
                    if content:
                        yield {"type": "text", "content": content}

                    reasoning = delta.get("reasoning_content")
                    if reasoning:
                        yield {"type": "thinking", "content": reasoning}

                    raw_tcs = delta.get("tool_calls") or []
                    for tc in raw_tcs:
                        idx = tc.get("index", 0)
                        if idx not in pending:
                            pending[idx] = {
                                "id": tc.get("id", ""),
                                "type": tc.get("type", "function"),
                                "function": {"name": "", "arguments": ""},
                            }
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            pending[idx]["function"]["name"] = fn["name"]
                        if "arguments" in fn:
                            pending[idx]["function"]["arguments"] += fn["arguments"]

                if pending:
                    resolved = []
                    for idx in sorted(pending):
                        tc = pending[idx]
                        arg_str = tc["function"]["arguments"]
                        try:
                            args = json.loads(arg_str) if arg_str.strip() else {}
                        except json.JSONDecodeError:
                            args = {}
                        resolved.append({
                            "id": tc["id"],
                            "function": {"name": tc["function"]["name"], "arguments": args},
                        })
                    yield {"type": "tool_calls", "calls": resolved}

    async def _handle_provider_error(self, provider, err: Exception):
        """处理Provider错误，更新状态"""
        error_type = "unknown"
        if is_quota_error(err):
            error_type = "quota"
        elif is_rate_limit_error(err):
            error_type = "rate_limit"
        elif is_connection_error(err):
            error_type = "connection"
        elif is_retryable_error(err):
            error_type = "retryable"
        provider_id = _get_provider_attr(provider, "id")
        name = _get_provider_attr(provider, "name", "unknown")
        logger.info("Provider %s error: type=%s", name, error_type)
        await self.storage.mark_provider_error(provider_id, error_type, str(err))