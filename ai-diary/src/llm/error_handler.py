"""LLM错误类型判断"""
import httpx


def is_quota_error(err: Exception) -> bool:
    """配额不足错误（仅匹配 402 Payment Required）"""
    if isinstance(err, httpx.HTTPStatusError):
        return err.response.status_code == 402
    msg = str(err).lower()
    return any(kw in msg for kw in ['insufficient_quota', 'quota_exhausted'])


def is_rate_limit_error(err: Exception) -> bool:
    """速率限制错误"""
    if isinstance(err, httpx.HTTPStatusError):
        return err.response.status_code == 429
    msg = str(err).lower()
    return any(kw in msg for kw in ['rate_limit', 'too_many_requests'])


def is_connection_error(err: Exception) -> bool:
    """连接错误"""
    msg = str(err).lower()
    keywords = ['connection', 'timeout', 'network', 'certificate', 'ssl', 'refused']
    return any(kw in msg for kw in keywords)


def is_retryable_error(err: Exception) -> bool:
    """可重试错误（服务器内部错误）"""
    if isinstance(err, httpx.HTTPStatusError):
        return err.response.status_code in [500, 502, 503, 504]
    return False