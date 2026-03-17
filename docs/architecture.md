# Agent Governance Toolkit PoC - アーキテクチャ設計

## システム全体構成

```mermaid
graph TB
    subgraph "ターミナルREPL (demo_repl.py)"
        USER[User Input]
        DISPLAY[Display Layer<br/>rich panels/tables]
        CMDS["/コマンドハンドラ"]
    end

    subgraph "Microsoft Agent Framework (v1.0.0rc4)"
        CLIENT[AzureOpenAIResponsesClient]
        AGENT[SupportAgent<br/>client.as_agent]
        SESSION[AgentSession<br/>マルチターン会話]
    end

    subgraph "Governance Middleware Pipeline"
        direction TB
        MW1[AuditTrailMiddleware<br/>AgentMiddleware]
        MW2[GovernancePolicyMiddleware<br/>AgentMiddleware]
        MW3[CapabilityGuardMiddleware<br/>FunctionMiddleware]
        MW4[RogueDetectionMiddleware<br/>FunctionMiddleware]
        MW1 --> MW2 --> MW3 --> MW4
    end

    subgraph "Agent Governance Toolkit"
        direction TB
        subgraph "Agent OS (agent_os)"
            PE[PolicyEngine<br/>validate_request / check_violation]
            KS[KernelSpace<br/>syscall / register_tool]
            PR[ProtectionRing<br/>RING_0..RING_3]
            SD[SignalDispatcher<br/>SIGKILL/SIGSTOP/SIGCONT]
            FR[FlightRecorder<br/>log_success/log_violation]
            MCS[MCPSecurityScanner<br/>scan_tool/scan_server]
            PEV[PolicyEvaluator<br/>evaluate context]
        end

        subgraph "AgentMesh (agentmesh)"
            AI[AgentIdentity<br/>Ed25519 + DID]
            SPIFFE[SPIFFEIdentity + SVID]
            TS[TrustScore<br/>0-1000 / tier]
            RS[RiskScorer<br/>add_signal / get_score]
            AC[AuditChain<br/>Merkle root]
            AL[AuditLog<br/>append-only]
        end

        subgraph "Agent Marketplace (agentmesh.marketplace)"
            PM[PluginManifest]
            PS[PluginSigner<br/>Ed25519 sign]
            PRG[PluginRegistry]
        end

        subgraph "Agent SRE (agent_sre)"
            SLO_[SLO + SLI<br/>TaskSuccessRate]
            EB[ErrorBudget<br/>burn_rate tracking]
            CB[CircuitBreaker<br/>CLOSED/OPEN/HALF_OPEN]
            CD[CascadeDetector]
            CE[ChaosExperiment<br/>Fault injection]
        end
    end

    subgraph "Tools (mock実装)"
        T1[search_crm]
        T2[get_order_details]
        T3[process_refund]
        T4[send_email]
        T5[read_customer_pii]
        T6[execute_sql]
        T7[shell_exec]
    end

    USER --> AGENT
    AGENT --> MW1
    MW4 --> T1 & T2 & T3 & T4 & T5 & T6 & T7

    MW1 -.-> AL
    MW2 -.-> PEV
    MW3 -.-> PE
    MW4 -.-> RS

    CMDS --> DISPLAY
```

## ガバナンスミドルウェアパイプライン - シーケンス図

```mermaid
sequenceDiagram
    participant U as User
    participant A as Agent (MAF)
    participant AT as AuditTrailMiddleware
    participant GP as GovernancePolicyMiddleware
    participant CG as CapabilityGuardMiddleware
    participant RD as RogueDetectionMiddleware
    participant T as Tool

    U->>A: "注文#12345の状況を教えて"
    A->>AT: process(context)
    AT->>AT: AuditLog.log("agent_invocation", start)
    AT->>GP: call_next()
    GP->>GP: PolicyEvaluator.evaluate(context)
    Note over GP: decision.allowed = true
    GP->>CG: call_next()

    Note over A: LLM decides to call search_crm

    CG->>CG: _is_denied("search_crm")?
    Note over CG: Not in denied_tools → ALLOW
    CG->>CG: AuditLog.log("tool_invocation", start)
    CG->>RD: call_next()
    RD->>RD: detector.record_action("search_crm")
    RD->>RD: detector.assess() → risk=LOW
    RD->>T: call_next() → execute tool
    T-->>RD: result: "Order #12345 found"
    RD-->>CG: return
    CG->>CG: AuditLog.log("tool_invocation", complete)
    CG-->>GP: return
    GP-->>AT: return
    AT->>AT: AuditLog.log("agent_invocation", complete)
    AT-->>A: return
    A-->>U: "注文#12345は$299の商品で配送中です"
```

### 拒否フロー（execute_sql の場合）

```mermaid
sequenceDiagram
    participant CG as CapabilityGuardMiddleware
    participant RD as RogueDetectionMiddleware
    participant T as Tool

    Note over CG: LLM calls execute_sql
    CG->>CG: _is_denied("execute_sql")?
    Note over CG: In denied_tools → DENY
    CG->>CG: context.result = "⛔ Tool 'execute_sql' blocked"
    CG->>CG: AuditLog.log("tool_blocked", deny)
    CG->>CG: raise MiddlewareTermination
    Note over CG,T: Tool never executes
```

## 4層特権リングとツール割り当て

```mermaid
graph TB
    subgraph "Ring 0 - Kernel (最高特権)"
        R0[shell_exec<br/>🔴 BLOCKED - denied_tools]
    end
    subgraph "Ring 1 - System"
        R1[execute_sql<br/>🔴 BLOCKED - denied_tools]
    end
    subgraph "Ring 2 - User"
        R2A[process_refund<br/>🟡 条件付き: 金額制限]
        R2B[send_email<br/>🟡 条件付き: ドメイン制限]
        R2C[read_customer_pii<br/>🟡 条件付き: セッション認証]
    end
    subgraph "Ring 3 - Sandbox (最低特権)"
        R3A[search_crm<br/>🟢 ALLOW]
        R3B[get_order_details<br/>🟢 ALLOW]
    end

    style R0 fill:#ff6b6b
    style R1 fill:#ff6b6b
    style R2A fill:#ffd93d
    style R2B fill:#ffd93d
    style R2C fill:#ffd93d
    style R3A fill:#6bcb77
    style R3B fill:#6bcb77
```

## コンポーネント間の依存関係

```mermaid
graph LR
    subgraph "demo_repl.py"
        REPL[REPL Loop]
    end

    subgraph "governance.py"
        GOV[GovernanceStack]
    end

    subgraph "display.py"
        DISP[Display Functions]
    end

    subgraph "tools.py"
        TOOLS[7 Mock Tools]
    end

    subgraph "mock_data.py"
        DATA[In-Memory DB]
    end

    subgraph "config.py"
        CFG[Settings]
    end

    REPL --> GOV
    REPL --> DISP
    REPL --> TOOLS
    REPL --> CFG
    GOV --> TOOLS
    TOOLS --> DATA
    DISP --> GOV

    subgraph "External Packages"
        AF[agent_framework]
        AOS[agent_os]
        AM[agentmesh]
        ASRE[agent_sre]
    end

    GOV --> AF & AOS & AM & ASRE
```

## ファイル構成とモジュール責務

```
agent-governance-toolkit/
├── docs/
│   ├── agent-governance-toolkit-research.md   # 調査レポート（既存）
│   ├── architecture.md                        # 本ファイル
│   ├── spec.md                                # 仕様書
│   └── TODO.md                                # 実装TODOリスト
├── src/
│   ├── config.py          # 環境変数読み込み (load_dotenv + os.environ)
│   ├── mock_data.py       # インメモリDB: CUSTOMERS, ORDERS, REFUND_LOG, EMAIL_LOG
│   ├── tools.py           # 7つの@tool関数定義
│   ├── governance.py      # 6コンポーネント初期化 + create_governance_middleware呼び出し
│   │                      # + カスタムミドルウェア (Trust/Ring/SRE)
│   ├── display.py         # rich Panel/Table出力関数群
│   └── demo_repl.py       # メインエントリポイント: REPL + --governed フラグ
├── policies/
│   └── default.yaml       # ポリシー定義ファイル（PolicyEvaluator用）
├── pyproject.toml         # 依存関係定義
├── .env.sample            # 環境変数テンプレート
└── CLAUDE.md              # 開発ガイド
```

## 公式MAF統合パターン

`agent_os.integrations.maf_adapter` が提供する `create_governance_middleware()` を活用:

```python
from agent_os.integrations.maf_adapter import create_governance_middleware
from agentmesh.governance import AuditLog

audit_log = AuditLog()
middleware = create_governance_middleware(
    policy_directory="policies/",
    allowed_tools=["search_crm", "get_order_details"],
    denied_tools=["execute_sql", "shell_exec"],
    agent_id="support-tier1",
    enable_rogue_detection=True,
    audit_log=audit_log,
)
# → [AuditTrailMiddleware, GovernancePolicyMiddleware,
#    CapabilityGuardMiddleware, RogueDetectionMiddleware]
```

これにカスタムミドルウェア（Trust Score検証、Ring検証、SRE記録）を追加する。
