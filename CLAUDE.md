# Agent Governance Toolkit PoC

## プロジェクト概要

Microsoft Agent Governance Toolkit の技術検証PoC。Microsoft Agent Framework上にカスタマーサポートエージェントを構築し、ツールキットの全6コンポーネントをデモする対話型REPL。

## 開発環境

- Python 3.11+
- パッケージマネージャ: uv
- Azure AI Foundry (Azure OpenAI Responses API)
- 既存の `agent_framework-poc` と同じAzure接続設定を使用

### セットアップ

```bash
uv sync
cp .env.sample .env
# .env に Azure AI Foundry の接続情報を設定
```

### 実行

```bash
# ガバナンスなし
python src/demo_repl.py

# ガバナンスあり
python src/demo_repl.py --governed
```

## 主要パッケージとAPI

### Microsoft Agent Framework
```python
from agent_framework.azure import AzureOpenAIResponsesClient
from agent_framework import FunctionMiddleware, FunctionInvocationContext, AgentMiddleware, AgentRunContext
from agent_framework import ai_function  # デコレータ（@tool ではなく @ai_function）
from agent_framework._middleware import MiddlewareException  # MiddlewareTerminationではない
```
- エージェント作成: `client.as_agent(name, instructions, tools, middleware)`
- セッション管理: `agent.create_session()` + `agent.run(input, session=session)`
- ミドルウェア: `process(self, context, next)` — `next(context)` と呼ぶ（`call_next()` ではない）
- ツール定義: `@ai_function(approval_mode="never_require")`

### Agent OS (agent_os v2.1.0)
```python
from agent_os import PolicyEngine, PolicyRule, ExecutionRequest, ExecutionContext
from agent_os import KernelSpace, ProtectionRing, SignalDispatcher, AgentSignal
from agent_os import FlightRecorder, MCPSecurityScanner, ToolFingerprint
from agent_os.policies import PolicyEvaluator, PolicyDecision
from agent_os.integrations.maf_adapter import (
    create_governance_middleware,      # ファクトリ関数
    GovernancePolicyMiddleware,        # AgentMiddleware
    CapabilityGuardMiddleware,         # FunctionMiddleware
    AuditTrailMiddleware,              # AgentMiddleware
    RogueDetectionMiddleware,          # FunctionMiddleware
)
```
- PolicyEngine: `validate_request(ExecutionRequest)`, `check_violation(role, tool, args)`
- KernelSpace: `create_agent_context()`, `syscall()`, `register_tool()`, `shutdown()`
- SignalDispatcher: `signal(AgentSignal)`, `is_running()`, `is_stopped()`, `is_terminated()`
- FlightRecorder: `log_success()`, `log_violation()`, `log_error()`, `get_log()`, `verify_integrity()`
- ProtectionRing: `RING_0_KERNEL`, `RING_1_DRIVERS`, `RING_2_SERVICES`, `RING_3_USER`
- AgentSignal: `SIGKILL`, `SIGSTOP`, `SIGCONT`, `SIGTERM`, `SIGPOLICY`, `SIGTRUST`

### AgentMesh (agentmesh)
```python
from agentmesh import AgentIdentity, SPIFFEIdentity, SVID, TrustScore
from agentmesh import RiskScorer, AuditChain, AuditLog, CapabilityRegistry
from agentmesh.marketplace.manifest import PluginManifest, PluginType
from agentmesh.marketplace.signing import PluginSigner, verify_signature
from agentmesh.marketplace.registry import PluginRegistry
```
- AgentIdentity: `create(name, sponsor, capabilities, organization)`, `sign()`, `verify_signature()`
- TrustScore: `meets_threshold(threshold)`, `update()`, `to_dict()`
- RiskScorer: `add_signal()`, `get_score()`, `recalculate()`
- AuditLog: `log(event_type, agent_did, action, data, outcome, ...)`

### Agent SRE (agent_sre)
```python
from agent_sre import SLO, SLI, ErrorBudget
from agent_sre.cascade.circuit_breaker import CircuitBreaker, CircuitBreakerConfig, CascadeDetector
from agent_sre.chaos.engine import ChaosExperiment, Fault, FaultType
```
- SLI: `__init__(name, target, window)`
- SLO: `__init__(name, indicators, error_budget, agent_id, description)`
- ErrorBudget: `__init__(total, consumed, burn_rate_alert, burn_rate_critical)`
- CircuitBreaker: `call()`, `record_success()`, `record_failure()`, `get_state()`
- ChaosExperiment: `start()`, `inject_fault()`, `calculate_resilience()`, `complete()`
- FaultType: `LATENCY_INJECTION`, `ERROR_INJECTION`, `PROMPT_INJECTION`, `TOOL_ABUSE`, etc.

## MAF統合の公式パターン

`create_governance_middleware()` でミドルウェアスタックを一括生成:
```python
from agent_os.integrations.maf_adapter import create_governance_middleware

middleware = create_governance_middleware(
    policy_directory="policies/",
    allowed_tools=["search_crm", "get_order_details"],
    denied_tools=["execute_sql", "shell_exec"],
    agent_id="support-tier1",
    enable_rogue_detection=True,
    audit_log=audit_log,
)
```

ミドルウェアの `process()` メソッドでは `next(context)` と呼ぶ。公式adapterは `call_next()` を使うが、実際のMAF APIは `next(context)` 形式。

## コーディング規約

- 型ヒント: 全関数に付与。`from __future__ import annotations` を使用
- import順序: stdlib → third-party → local
- 非同期: `async/await` を使用。同期的な処理も `async def` で統一
- エラー処理: `MiddlewareTermination` を raise してツール呼び出しをブロック
- 表示: `rich` ライブラリの Panel, Table, Text, Progress を使用
- 日本語: REPL出力は日本語、コード内コメントは英語

## ドキュメント

- `docs/spec.md` — 仕様書（ツールIF、コンポーネント初期化パラメータ）
- `docs/architecture.md` — アーキテクチャ図（Mermaid）
- `docs/TODO.md` — 実装TODOリスト
- `docs/agent-governance-toolkit-research.md` — 調査レポート
