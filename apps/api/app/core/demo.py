"""Disable inference, queues and ephemeral media writes in the free cloud demo."""

from app.core.errors import AppError


def check_demo_request(method: str, path: str):
    if method in {"GET", "HEAD", "OPTIONS"}:
        return
    path = path.rstrip("/")
    prefixes = (
        "/api/v1/admin",
        "/api/v1/products",
        "/api/v1/stylist/photo-try-on",
        "/api/v1/stylist/virtual-try-on",
        "/api/v1/vell/admin",
        "/api/v1/vell/voice",
        "/api/v1/vell/live-try-on",
        "/api/v1/vell/try-on",
        "/api/v1/vell/try-ons",
        "/api/v1/vell/try-on-results",
    )
    blocked = any(path == prefix or path.startswith(prefix + "/") for prefix in prefixes)
    # Commands can enqueue bound try-on jobs as well as change the outfit.
    blocked |= path.startswith("/api/v1/vell/conversations/") and path.endswith("/commands")
    if blocked:
        raise AppError(
            503,
            "DEMO_FEATURE_DISABLED",
            "Bản demo miễn phí tắt AI tạo ảnh, thoại, xử lý nền và cập nhật catalog/ảnh.",
        )
