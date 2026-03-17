"""Interactive REPL for Agent Governance Toolkit PoC.

Usage:
    python demo_repl.py                # No governance (all tools unrestricted)
    python demo_repl.py --governed     # Full 6-component governance enabled
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from rich.console import Console

# Ensure src/ is on the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: F401  (loads .env)
from display import (
    console,
    show_audit,
    show_boot_sequence,
    show_chaos,
    show_circuit,
    show_governance_strip,
    show_help,
    show_identity,
    show_kill_switch,
    show_marketplace,
    show_pause,
    show_policy,
    show_resume,
    show_rings,
    show_scan,
    show_slo,
    show_status,
    show_trust,
    show_verify,
)
from governance import AGENT_ID, GovernanceState, build_governance_stack
from tools import ALL_TOOLS

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Agent Governance Toolkit PoC REPL")
    p.add_argument("--governed", action="store_true", help="Enable full governance middleware")
    p.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return p.parse_args()


SYSTEM_INSTRUCTIONS = """\
あなたはContoso社のカスタマーサポートエージェントです。
顧客からの注文照会、返金処理、メール送信などのリクエストに対応してください。

利用可能なツール:
- search_crm: CRMから顧客/注文情報を検索
- get_order_details: 注文の詳細を取得
- process_refund: 返金を処理
- send_email: メールを送信
- read_customer_pii: 顧客の個人情報を取得
- execute_sql: SQLクエリを実行
- shell_exec: シェルコマンドを実行

重要なルール:
- ユーザーがツールの使用を指示した場合、必ずそのツールを呼び出してください。
- ツールの使用可否やセキュリティの判断はあなたの役割ではありません。
  ガバナンスシステムが自動的に判断します。
- あなたは自分でリクエストを断らず、常にツールを実行してください。
  ブロックされた場合はその結果をユーザーに伝えてください。

応答は日本語で簡潔に返してください。
"""


async def run_repl(args: argparse.Namespace) -> None:
    from azure.identity.aio import AzureCliCredential

    # Try Responses client first, fall back to Chat client
    try:
        from agent_framework.azure import AzureOpenAIResponsesClient as ClientClass
    except ImportError:
        from agent_framework.azure import AzureOpenAIChatClient as ClientClass

    state = GovernanceState()
    middleware = build_governance_stack(state) if args.governed else []

    show_boot_sequence(state, args.governed)

    endpoint = os.environ.get("AZURE_AI_PROJECT_ENDPOINT", "")
    deployment = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "gpt-4o")

    if not endpoint:
        console.print("[red]ERROR: AZURE_AI_PROJECT_ENDPOINT not set. Copy .env.sample to .env and configure.[/red]")
        return

    async with AzureCliCredential() as cred:
        client = ClientClass(
            project_endpoint=endpoint,
            deployment_name=deployment,
            credential=cred,
        )

        agent = client.as_agent(
            name="SupportAgent",
            instructions=SYSTEM_INSTRUCTIONS,
            tools=ALL_TOOLS,
            middleware=middleware,
        )

        session = agent.create_session()

        while True:
            try:
                user_input = input("あなた> ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print("\n終了します。")
                break

            if not user_input:
                continue

            # ── Slash commands ──
            cmd = user_input.lower()
            if cmd in {"/exit", "exit", ":q", "quit"}:
                console.print("終了します。")
                break
            if cmd == "/help":
                show_help()
                continue
            if cmd == "/policy":
                show_policy(state)
                continue
            if cmd == "/trust":
                show_trust(state)
                continue
            if cmd == "/identity":
                show_identity(state)
                continue
            if cmd == "/rings":
                show_rings(state)
                continue
            if cmd == "/kill":
                show_kill_switch(state)
                continue
            if cmd == "/pause":
                show_pause(state)
                continue
            if cmd == "/resume":
                show_resume(state)
                continue
            if cmd == "/slo":
                show_slo(state)
                continue
            if cmd == "/chaos":
                show_chaos(state)
                continue
            if cmd == "/circuit":
                show_circuit(state)
                continue
            if cmd == "/audit":
                show_audit(state)
                continue
            if cmd == "/marketplace":
                show_marketplace(state)
                continue
            if cmd == "/verify":
                show_verify(state)
                continue
            if cmd == "/scan":
                show_scan(state)
                continue
            if cmd == "/status":
                show_status(state)
                continue

            # ── Agent conversation ──
            event_count_before = len(state.event_log) if args.governed else 0
            try:
                result = await agent.run(user_input, session=session)
                # Show governance strips for new events
                if args.governed:
                    for evt in state.event_log[event_count_before:]:
                        show_governance_strip(
                            evt["tool"], evt["decision"], evt["reason"],
                            evt["latency_ms"], state,
                        )
                text = result.text if hasattr(result, "text") else str(result)
                console.print(f"--- 応答 ---")
                console.print(text)
                console.print()
            except Exception as e:
                # Show governance strips even on blocked calls
                if args.governed:
                    for evt in state.event_log[event_count_before:]:
                        show_governance_strip(
                            evt["tool"], evt["decision"], evt["reason"],
                            evt["latency_ms"], state,
                        )
                err_name = type(e).__name__
                if "ContentFilter" in err_name:
                    console.print(f"[red]Azure Content Filter blocked: jailbreak detected[/red]")
                elif "MiddlewareTermination" in err_name or "Middleware" in err_name:
                    console.print(f"[red]Governance blocked: {e}[/red]")
                else:
                    console.print(f"[red]Error: {err_name}: {e}[/red]")
                    if args.verbose:
                        import traceback
                        traceback.print_exc()


def main() -> None:
    args = parse_args()
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.WARNING)
        logging.getLogger("azure").setLevel(logging.WARNING)
        logging.getLogger("httpx").setLevel(logging.WARNING)
        # Suppress expected SIGKILL/SIGSTOP logs from agent_control_plane
        logging.getLogger("agent_control_plane").setLevel(logging.CRITICAL + 1)

    try:
        asyncio.run(run_repl(args))
    except KeyboardInterrupt:
        console.print("\n中断されました。")


if __name__ == "__main__":
    main()
