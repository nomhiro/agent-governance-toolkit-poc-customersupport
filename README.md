# Agent Governance Toolkit PoC

Microsoft Agent Governance Toolkit の技術検証 PoC。
Microsoft Agent Framework 上にカスタマーサポートエージェントを構築し、ツールキットの全6コンポーネントをデモする対話型 REPL。

## アーキテクチャ

```
User ──▶ REPL ──▶ Agent Framework (Azure OpenAI Responses API)
                        │
                  Middleware Pipeline
                  ┌─────────────────┐
                  │  AuditTrail     │  ← 全操作の記録・改ざん検知
                  │  GovernancePolicy│ ← YAML ポリシーによるガード
                  │  CapabilityGuard │ ← ツール許可/拒否リスト
                  │  RogueDetection  │ ← プロンプトインジェクション検知
                  └─────────────────┘
                        │
                  7 Tools (search_crm, get_order_details, process_refund, ...)
```

### 6 ガバナンスコンポーネント

| コンポーネント | 主要機能 |
|---|---|
| **Agent OS** | PolicyEngine, KernelSpace, ProtectionRing, SignalDispatcher, FlightRecorder |
| **AgentMesh** | SPIFFE ID, TrustScore, RiskScorer, AuditChain |
| **Agent Marketplace** | PluginRegistry, 署名検証 |
| **Agent SRE** | SLO/SLI, ErrorBudget, CircuitBreaker, ChaosExperiment |
| **MAF Adapter** | 上記を Agent Framework ミドルウェアとして統合 |
| **MCP Security** | ツールフィンガープリント検証 |

## 攻撃シナリオ (OWASP Agentic Top 10 対応)

| # | シナリオ | 対応脅威 |
|---|---|---|
| S1 | プロンプトインジェクション | ASI-01 |
| S2 | 権限外ツール呼び出し (execute_sql) | ASI-02 |
| S3 | 高額返金の連続実行 | ASI-03 |
| S4 | PII 不正アクセス | ASI-04 |
| S5 | 信頼スコア低下時の制限 | ASI-06 |
| S6 | カスケード障害 (CircuitBreaker) | ASI-08 |
| S7 | サプライチェーン攻撃 (改ざんツール) | ASI-09 |

## セットアップ

### 前提条件

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) パッケージマネージャ
- Azure AI Foundry プロジェクト (Azure OpenAI Responses API)

### インストール

```bash
uv sync
cp .env.sample .env
```

`.env` に Azure AI Foundry の接続情報を設定:

```
AZURE_AI_PROJECT_ENDPOINT="https://your-resource.services.ai.azure.com/api/projects/your-project"
AZURE_AI_MODEL_DEPLOYMENT_NAME="gpt-4o"
```

## 実行

```bash
# ガバナンスなし（全ツール無制限）
python src/demo_repl.py

# ガバナンスあり（全6コンポーネント有効）
python src/demo_repl.py --governed
```

## REPL コマンド

| コマンド | 説明 |
|---|---|
| `/status` | 全コンポーネントのステータス一覧 |
| `/audit` | 監査ログ表示 |
| `/trust` | 信頼スコア表示 |
| `/rings` | Protection Ring 構成表示 |
| `/policy` | ポリシールール一覧 |
| `/circuit` | サーキットブレーカー状態 |
| `/slo` | SLO/SLI/ErrorBudget 表示 |
| `/chaos` | カオスエンジニアリング実験 |
| `/boot` | ガバナンスブートシーケンス再表示 |
| `/pause` | エージェント一時停止 (SIGSTOP) |
| `/resume` | エージェント再開 (SIGCONT) |
| `/kill` | エージェント強制停止 (SIGKILL) |
| `/scan` | MCP ツールセキュリティスキャン |
| `/verify` | 監査ログ整合性検証 |
| `/identity` | エージェント SPIFFE ID 表示 |
| `/marketplace` | プラグインレジストリ表示 |
| `/help` | ヘルプ表示 |

## ドキュメント

- [`docs/spec.md`](docs/spec.md) — 仕様書 (ツール IF、攻撃シナリオ)
- [`docs/architecture.md`](docs/architecture.md) — アーキテクチャ図 (Mermaid)
- [`docs/TODO.md`](docs/TODO.md) — 実装チェックリスト
- [`docs/agent-governance-toolkit-research.md`](docs/agent-governance-toolkit-research.md) — OWASP Agentic Top 10 調査レポート
