"""Starter workflows. Wallet ids and hosts are placeholders the user fills in."""

TEMPLATES = [
    {
        "key": "approve_large_transfers",
        "name": "Approve large transfers",
        "description": "Transfers above a threshold wait for a finance approver; smaller ones go straight through. "
        "Fraud screening and wallet limits still apply to every transfer.",
        "graph": {
            "nodes": [
                {
                    "id": "start",
                    "type": "trigger",
                    "config": {"type": "manual"},
                    "position": {"x": 0, "y": 120},
                },
                {
                    "id": "check",
                    "type": "condition",
                    "config": {"expression": "decimal(input.amount) > decimal('1000')"},
                    "position": {"x": 240, "y": 120},
                },
                {
                    "id": "approve",
                    "type": "approval",
                    "config": {
                        "approver_role": "finance",
                        "message": "Transfer of {{ input.amount }} {{ input.currency }} needs approval",
                    },
                    "position": {"x": 480, "y": 40},
                },
                {
                    "id": "pay_big",
                    "type": "payment",
                    "config": {
                        "source_wallet_id": "{{ input.source_wallet_id }}",
                        "dest_wallet_id": "{{ input.dest_wallet_id }}",
                        "amount": "input.amount",
                        "currency": "EUR",
                        "max_amount": "25000.00",
                    },
                    "position": {"x": 720, "y": 40},
                },
                {
                    "id": "pay_small",
                    "type": "payment",
                    "config": {
                        "source_wallet_id": "{{ input.source_wallet_id }}",
                        "dest_wallet_id": "{{ input.dest_wallet_id }}",
                        "amount": "input.amount",
                        "currency": "EUR",
                        "max_amount": "1000.00",
                    },
                    "position": {"x": 480, "y": 200},
                },
                {
                    "id": "done",
                    "type": "end",
                    "config": {},
                    "position": {"x": 960, "y": 120},
                },
            ],
            "edges": [
                {"source": "start", "target": "check"},
                {"source": "check", "target": "approve", "branch": "true"},
                {"source": "check", "target": "pay_small", "branch": "false"},
                {"source": "approve", "target": "pay_big"},
                {"source": "pay_big", "target": "done"},
                {"source": "pay_small", "target": "done"},
            ],
        },
    },
    {
        "key": "failed_payment_alert",
        "name": "Alert on failed payments",
        "description": "When a payment fails, post it to your incident webhook. Add the host to "
        "WORKFLOW_HTTP_ALLOWLIST first.",
        "graph": {
            "nodes": [
                {
                    "id": "start",
                    "type": "trigger",
                    "config": {"type": "event", "event": "payment.failed"},
                    "position": {"x": 0, "y": 80},
                },
                {
                    "id": "note",
                    "type": "notify",
                    "config": {
                        "message": "Payment {{ payment.id }} failed: {{ payment.failure_code }}"
                    },
                    "position": {"x": 240, "y": 80},
                },
                {
                    "id": "post",
                    "type": "http_request",
                    "config": {
                        "method": "POST",
                        "url": "https://hooks.example.com/flowlet",
                    },
                    "position": {"x": 480, "y": 80},
                },
            ],
            "edges": [
                {"source": "start", "target": "note"},
                {"source": "note", "target": "post"},
            ],
        },
    },
    {
        "key": "review_queue_triage",
        "name": "Triage the review queue",
        "description": "When a payment is held for review, tag high-value ones so analysts see them first.",
        "graph": {
            "nodes": [
                {
                    "id": "start",
                    "type": "trigger",
                    "config": {"type": "event", "event": "payment.requires_review"},
                    "position": {"x": 0, "y": 80},
                },
                {
                    "id": "big",
                    "type": "condition",
                    "config": {
                        "expression": "decimal(payment.amount) >= decimal('5000')"
                    },
                    "position": {"x": 240, "y": 80},
                },
                {
                    "id": "urgent",
                    "type": "notify",
                    "config": {"message": "High-value review: {{ payment.id }}"},
                    "position": {"x": 480, "y": 20},
                },
                {
                    "id": "normal",
                    "type": "notify",
                    "config": {"message": "Review queued: {{ payment.id }}"},
                    "position": {"x": 480, "y": 140},
                },
            ],
            "edges": [
                {"source": "start", "target": "big"},
                {"source": "big", "target": "urgent", "branch": "true"},
                {"source": "big", "target": "normal", "branch": "false"},
            ],
        },
    },
]


def get_template(key):
    return next((t for t in TEMPLATES if t["key"] == key), None)
