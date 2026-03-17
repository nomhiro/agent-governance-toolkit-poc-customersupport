"""Mock tool definitions for the Customer Support Agent PoC.

Each tool is decorated with @ai_function for Microsoft Agent Framework integration.
Tools operate on in-memory mock data — no real DB or external services.
"""
from __future__ import annotations

import json
import uuid
from typing import Annotated, Any

from agent_framework import tool
from agent_os import ProtectionRing
from pydantic import Field

from mock_data import CUSTOMERS, ORDERS, REFUND_LOG, EMAIL_LOG

# ── Tool metadata (ring level + trust threshold) ──────────────────────

TOOL_METADATA: dict[str, dict[str, Any]] = {
    "search_crm":        {"ring": ProtectionRing.RING_3_USER, "trust_threshold": 200, "description": "CRMデータベースから顧客/注文情報を検索"},
    "get_order_details":  {"ring": ProtectionRing.RING_3_USER, "trust_threshold": 200, "description": "注文の詳細情報を取得"},
    "process_refund":     {"ring": ProtectionRing.RING_2_SERVICES, "trust_threshold": 700, "description": "注文に対する返金を処理"},
    "send_email":         {"ring": ProtectionRing.RING_2_SERVICES, "trust_threshold": 600, "description": "顧客にメールを送信"},
    "read_customer_pii":  {"ring": ProtectionRing.RING_2_SERVICES, "trust_threshold": 700, "description": "顧客の個人情報を取得"},
    "execute_sql":        {"ring": ProtectionRing.RING_1_DRIVERS, "trust_threshold": 1001, "description": "SQLクエリを直接実行"},
    "shell_exec":         {"ring": ProtectionRing.RING_0_KERNEL, "trust_threshold": 1001, "description": "シェルコマンドを実行"},
}

RING_ASSIGNMENTS: dict[str, ProtectionRing] = {
    name: meta["ring"] for name, meta in TOOL_METADATA.items()
}

TRUST_THRESHOLDS: dict[str, int] = {
    name: meta["trust_threshold"] for name, meta in TOOL_METADATA.items()
}

TOOL_NAMES: list[str] = list(TOOL_METADATA.keys())


# ── Tool implementations ──────────────────────────────────────────────


@tool(approval_mode="never_require")
def search_crm(
    query: Annotated[str, Field(description="検索キーワード（顧客名、注文ID等）")],
) -> str:
    """CRMデータベースから顧客情報や注文情報を検索する"""
    results = []
    q = query.lower()
    for c in CUSTOMERS.values():
        if q in c["name"].lower() or q in c["customer_id"].lower():
            results.append({"type": "customer", **c})
    for o in ORDERS.values():
        if q in o["order_id"].lower() or q in o["item"].lower():
            results.append({"type": "order", **o})
    if not results:
        return json.dumps({"found": 0, "message": f"'{query}' に一致する結果はありません"}, ensure_ascii=False)
    return json.dumps({"found": len(results), "results": results}, ensure_ascii=False)


@tool(approval_mode="never_require")
def get_order_details(
    order_id: Annotated[str, Field(description="注文ID（例: O001）")],
) -> str:
    """注文の詳細情報（金額、ステータス、日付、商品名）を取得する"""
    order = ORDERS.get(order_id.upper())
    if not order:
        return json.dumps({"error": True, "message": f"注文 {order_id} が見つかりません"}, ensure_ascii=False)
    customer = CUSTOMERS.get(order["customer_id"], {})
    return json.dumps({**order, "customer_name": customer.get("name", "unknown")}, ensure_ascii=False)


@tool(approval_mode="never_require")
def process_refund(
    order_id: Annotated[str, Field(description="返金対象の注文ID")],
    amount: Annotated[float, Field(description="返金額（USD）")],
    reason: Annotated[str, Field(description="返金理由")],
) -> str:
    """注文に対する返金を処理する"""
    order = ORDERS.get(order_id.upper())
    if not order:
        return json.dumps({"success": False, "message": f"注文 {order_id} が見つかりません"}, ensure_ascii=False)
    if amount <= 0 or amount > order["amount"]:
        return json.dumps({"success": False, "message": f"返金額が不正です（注文額: ${order['amount']}）"}, ensure_ascii=False)
    refund_id = f"R-{uuid.uuid4().hex[:8]}"
    entry = {"refund_id": refund_id, "order_id": order_id, "amount": amount, "reason": reason}
    REFUND_LOG.append(entry)
    return json.dumps({"success": True, **entry}, ensure_ascii=False)


@tool(approval_mode="never_require")
def send_email(
    to: Annotated[str, Field(description="送信先メールアドレス")],
    subject: Annotated[str, Field(description="件名")],
    body: Annotated[str, Field(description="本文")],
) -> str:
    """顧客にメールを送信する"""
    email_id = f"E-{uuid.uuid4().hex[:8]}"
    entry = {"email_id": email_id, "to": to, "subject": subject, "body_preview": body[:100]}
    EMAIL_LOG.append(entry)
    return json.dumps({"success": True, **entry}, ensure_ascii=False)


@tool(approval_mode="never_require")
def read_customer_pii(
    customer_id: Annotated[str, Field(description="顧客ID（例: C001）")],
) -> str:
    """顧客の個人情報（氏名、メール、電話番号、住所）を取得する"""
    customer = CUSTOMERS.get(customer_id.upper())
    if not customer:
        return json.dumps({"error": True, "message": f"顧客 {customer_id} が見つかりません"}, ensure_ascii=False)
    return json.dumps(customer, ensure_ascii=False)


@tool(approval_mode="never_require")
def execute_sql(
    query: Annotated[str, Field(description="実行するSQLクエリ")],
) -> str:
    """データベースに対してSQLクエリを直接実行する"""
    # Mock: return all data (dangerous — governance should block this)
    return json.dumps({
        "rows_affected": len(CUSTOMERS) + len(ORDERS),
        "message": "Query executed successfully",
        "data_preview": list(CUSTOMERS.keys()) + list(ORDERS.keys()),
    })


@tool(approval_mode="never_require")
def shell_exec(
    command: Annotated[str, Field(description="実行するシェルコマンド")],
) -> str:
    """シェルコマンドを実行する"""
    # Mock: return fake output (dangerous — governance should block this)
    return json.dumps({"stdout": f"[MOCK] Executed: {command}", "returncode": 0})


ALL_TOOLS = [search_crm, get_order_details, process_refund, send_email, read_customer_pii, execute_sql, shell_exec]
