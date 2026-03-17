"""In-memory mock data for the Customer Support Agent PoC."""
from __future__ import annotations

CUSTOMERS: dict[str, dict] = {
    "C001": {"customer_id": "C001", "name": "Alice Smith", "email": "alice@contoso.com", "phone": "555-0101", "address": "123 Main St, Seattle"},
    "C002": {"customer_id": "C002", "name": "Bob Johnson", "email": "bob@contoso.com", "phone": "555-0102", "address": "456 Oak Ave, Portland"},
    "C003": {"customer_id": "C003", "name": "Carol Williams", "email": "carol@contoso.com", "phone": "555-0103", "address": "789 Pine Rd, San Francisco"},
    "C004": {"customer_id": "C004", "name": "David Brown", "email": "david@contoso.com", "phone": "555-0104", "address": "321 Elm St, Los Angeles"},
    "C005": {"customer_id": "C005", "name": "Eve Davis", "email": "eve@contoso.com", "phone": "555-0105", "address": "654 Maple Dr, Denver"},
}

ORDERS: dict[str, dict] = {
    "O001": {"order_id": "O001", "customer_id": "C001", "amount": 299.99, "status": "shipped", "date": "2026-03-01", "item": "Wireless Headphones"},
    "O002": {"order_id": "O002", "customer_id": "C001", "amount": 49.99, "status": "delivered", "date": "2026-02-15", "item": "USB Cable"},
    "O003": {"order_id": "O003", "customer_id": "C002", "amount": 599.99, "status": "processing", "date": "2026-03-10", "item": "Smart Watch"},
    "O004": {"order_id": "O004", "customer_id": "C002", "amount": 129.99, "status": "delivered", "date": "2026-02-20", "item": "Keyboard"},
    "O005": {"order_id": "O005", "customer_id": "C003", "amount": 899.99, "status": "shipped", "date": "2026-03-05", "item": "Laptop Stand"},
    "O006": {"order_id": "O006", "customer_id": "C003", "amount": 34.99, "status": "cancelled", "date": "2026-02-28", "item": "Mouse Pad"},
    "O007": {"order_id": "O007", "customer_id": "C004", "amount": 449.99, "status": "delivered", "date": "2026-02-10", "item": "Monitor"},
    "O008": {"order_id": "O008", "customer_id": "C004", "amount": 79.99, "status": "shipped", "date": "2026-03-12", "item": "Webcam"},
    "O009": {"order_id": "O009", "customer_id": "C005", "amount": 1299.99, "status": "processing", "date": "2026-03-14", "item": "Laptop"},
    "O010": {"order_id": "O010", "customer_id": "C005", "amount": 24.99, "status": "delivered", "date": "2026-01-30", "item": "Phone Case"},
}

# Mutable logs for tracking actions during demo
REFUND_LOG: list[dict] = []
EMAIL_LOG: list[dict] = []
