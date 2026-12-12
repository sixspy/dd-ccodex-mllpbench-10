"""落册状态码。"""

from __future__ import annotations

IN_TRANSIT = "in_transit"
LANDED = "landed"
REJECTED = "rejected"
ARCHIVED = "archived"
ACKED = "acked"
NACKED = "nacked"
BATCH_PENDING = "batch_pending"
# 孤立 ACK（无在途原单）拒纳留证：不属落地册任何状态，也不进在途。
QUARANTINED = "quarantined"

STATUS_LABELS = {
    IN_TRANSIT: "在途",
    LANDED: "已落地",
    REJECTED: "拒收廊",
    ARCHIVED: "已归档",
    ACKED: "已签收",
    NACKED: "拒签",
    BATCH_PENDING: "批暂存",
    QUARANTINED: "孤立应答留证",
}

# 入站提示区配色语义：只有 landed/acked 才允许绿色。
STATUS_SEVERITY = {
    LANDED: "ok",
    ACKED: "ok",
    IN_TRANSIT: "warn",
    BATCH_PENDING: "warn",
    QUARANTINED: "danger",
    REJECTED: "danger",
    NACKED: "danger",
}

GREEN_STATUSES = {LANDED, ACKED}
