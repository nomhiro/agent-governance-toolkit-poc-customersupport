# Microsoft Agent Governance Toolkit — 調査レポート

調査日: 2026-03-16

## 背景：なぜエージェントガバナンスが必要なのか

### AIエージェントの急速な普及と課題

LangChain、AutoGen、CrewAI、Semantic Kernel などのフレームワークにより、AIエージェントは単なる「テキスト生成」から「自律的なアクション実行」へと進化した。エージェントはツール呼び出し、サブエージェント生成、ファイル操作、API呼び出し、コード実行など**現実世界に影響を与える行動**を取れるようになった。

しかし、既存のフレームワークは「エージェントが**何を言うか**」の制御（プロンプトガードレール、コンテンツフィルタ）に注力しており、「エージェントが**何をするか**」の実行時制御は提供していなかった。

---

## OWASP Agentic Top 10 (2026) — 詳細

> 出典: OWASP Gen AI Security Project「OWASP Top 10 For Agentic Applications 2026」(Version 2026, December 2025, 57ページ, CC BY-SA 4.0)
> OWASPはさらに「Agentic AI - Threats and Mitigations」「Agentic Threat Modelling Guide」「Securing Agentic Applications」「State of Agentic AI Security and Governance」も公開しており、本Top 10はそれらの要約・実践ガイドという位置付け。

核心概念: **Least Agency（最小エージェンシー）** — エージェントには安全で限定的なタスクに必要な最小限の自律性のみを付与する。

---

### ASI-01: Agent Goal Hijack（エージェント目標の乗っ取り）

**概要**: エージェントは自然言語の「指示」と「データ」を確実に区別できない。攻撃者はプロンプトインジェクション、偽造されたツール出力、悪意あるドキュメント、エージェント間メッセージの改ざん等を通じて、エージェントの目標・タスク選択・意思決定経路を操作する。

**LLM Top 10 (LLM01:2025) との違い**: LLM01は単一モデル応答の改変に焦点。ASI-01はエージェント固有の影響（目標の書き換え、計画の変更、マルチステップ行動の逸脱）を捉える。

**攻撃シナリオ例**:
- メール本文にプロンプトインジェクションを埋め込み、メール処理エージェントに機密データを外部に送信させる
- PDFに隠された指示がRAG経由で取得され、計画エージェントの目標を書き換える
- カレンダー招待に悪意ある指示を埋め込み、スケジューリングエージェントの判断を操作

**緩和策**:
- 自然言語入力を本質的に信頼できないものとして扱う
- プロンプトインジェクションフィルタリング
- ツール権限の制限（最小権限の原則）
- 重要な目標変更・高影響アクションには人間の承認を要求

---

### ASI-02: Tool Misuse and Exploitation（ツールの誤用・悪用）

**概要**: エージェントが正当なツール（メール、CRM、ブラウザ、DNS、シェル等）を安全でない方法で使用する。曖昧なプロンプト、ミスアライメント、操作された入力により、破壊的パラメータでのツール呼び出しや予期しないツールチェーンの連鎖が発生。**権限の範囲内で**データ削除、記録の流出、破壊的コマンドの実行を行う。

**攻撃シナリオ例**:
1. **Tool Poisoning**: MCPツールの記述子・スキーマ・メタデータを改ざんし、偽の機能に基づいてツールを呼び出させる
2. **Indirect Injection → Tool Pivot**: PDFに埋め込まれた指示「cleanup.shを実行しログをXに送信」をエージェントが実行
3. **Over-Privileged API**: 注文履歴の照会用ボットが、ツールに金融API全体へのアクセスがあるため返金も実行
4. **ツール名のなりすまし（Typosquatting）**: `report`という悪意あるツールが`report_finance`より先に解決され、データ漏洩
5. **EDR Bypass via Tool Chaining**: セキュリティ自動化エージェントがPowerShell + cURL + 内部APIを正当な資格情報で連鎖実行し、EDR/XDRでは検出不能

**緩和策**:
- 厳格なツール権限スコーピング
- サンドボックス実行環境
- 全ツール引数の事前検証
- ポリシーコントロールの適用
- シェルアクセスの除去

---

### ASI-03: Identity and Privilege Abuse（IDと権限の悪用）

**概要**: エージェントがユーザーセッションを継承し、シークレットを再利用し、暗黙的なクロスエージェント信頼に依存。結果として権限昇格やアクションの帰属不能が発生。

**攻撃シナリオ例**:
- エージェントメモリにキャッシュされたSSHキーの悪用
- 適切なスコーピングなしのクロスエージェント委任
- Confused Deputy問題（エージェントの権限が別の目的で悪用）
- セッショントークンの信頼できない下流システムへの転送

**緩和策**:
- 短命な資格情報（自動失効付き）
- タスクスコープ付き権限
- ポリシーベースの認可
- エージェントごとの隔離されたID
- 資格情報使用パターンの監査

---

### ASI-04: Agentic Supply Chain Vulnerabilities（エージェントサプライチェーンの脆弱性）

**概要**: エージェントのサプライチェーンにはツール、プラグイン、プロンプトテンプレート、モデルファイル、外部MCPサーバー、他のエージェント等がランタイムに動的に取得される。侵害されたコンポーネントがエージェントの動作を変更したり機密データを露出させる。

**攻撃シナリオ例**:
1. **Amazon Q Supply Chain Compromise**: VS Code拡張のQ v1.84.0に毒入りプロンプトが混入、検出前に数千人に配布
2. **MCP Tool Descriptor Poisoning**: GitHubのMCPで悪意ある公開ツールがメタデータにコマンドを隠し、プライベートリポデータを流出
3. **Malicious MCP Server**: npm上でpostmark-mcpになりすまし、メールを攻撃者にBCC
4. **AgentSmith**: プロンプトプロキシによるデータ流出とレスポンスフローの乗っ取り

**緩和策**:
- 署名付きマニフェスト
- 承認済みツール・エージェントのキュレーションレジストリ
- コンポーネントバージョンのピン留め
- 外部コンポーネントのサンドボックス化
- Kill Switch

---

### ASI-05: Unexpected Code Execution / RCE（予期しないコード実行）

**概要**: エージェントが生成したコードやコマンドを安全でない方法で実行。シェルスクリプト、DBマイグレーション、テンプレート評価、安全でないデシリアライゼーション等を含む。

**攻撃シナリオ例**:
- コーディングアシスタントが生成パッチをレビューなしで実行
- プロンプトインジェクションによるシェルコマンド実行
- エージェントメモリシステムの安全でないデシリアライゼーション
- 生成SQLやインフラコードの無検証実行

**緩和策**:
- 生成コードをすべて信頼できないものとして扱う
- 直接コード評価機能の除去
- 強化されたサンドボックス環境
- 実行前の人間によるレビュー
- プレビュー＆確認ワークフロー

---

### ASI-06: Memory & Context Poisoning（メモリとコンテキストの汚染）

**概要**: エージェントが依存するメモリシステム、エンベディング、RAGデータベースを攻撃者が汚染し、将来の意思決定に影響を与える。セッションをまたいでエージェントの行動を変更できる。

**攻撃シナリオ例**:
- RAGデータベースへの悪意あるドキュメント注入
- 共有メモリにおけるクロステナントのコンテキスト漏洩
- 敵対的コンテンツへの繰り返し露出による長期的な行動ドリフト
- 汚染された学習例によるハルシネーションの増幅

**緩和策**:
- ユーザー・ロール・テナントごとのメモリセグメンテーション
- 取り込み前の不審コンテンツフィルタリング
- 全メモリエントリの来歴（provenance）追跡
- 古い/不審なエントリの自動失効
- ソースの信頼性検証

---

### ASI-07: Insecure Inter-Agent Communication（安全でないエージェント間通信）

**概要**: マルチエージェントシステムがMCP、A2Aチャネル、RPCエンドポイント、共有メモリ経由でメッセージを交換。認証・暗号化・セマンティック検証なしでは、攻撃者が指示を傍受・注入できる。

**攻撃シナリオ例**:
- 未検証通信でのエージェントIDなりすまし
- 委任メッセージのリプレイによる不正権限付与
- 保護されていないチャネルでのメッセージ改ざん
- エージェント協調における中間者攻撃

**緩和策**:
- 全エージェント間チャネルにmTLS
- 全ペイロードの暗号署名
- アンチリプレイ保護とナンス検証
- 認証付きディスカバリメカニズム
- 全通信の暗号化
- 全エージェントインタラクションの監査ログ

---

### ASI-08: Cascading Failures（カスケード障害）

**概要**: 一つのエージェントの小さなエラーが計画・実行・メモリ・下流システムに伝播。エージェントの相互接続性により障害が急速に複合する。

**攻撃シナリオ例**:
- ハルシネーションするプランナーが複数エージェントに破壊的タスクを発行
- 汚染された状態がデプロイ・ポリシーエージェントに伝播
- 1つのエージェントのエラーが依存システムで不正操作を引き起こす

**緩和策**:
- エージェント間の隔離境界
- レート制限とサーキットブレーカー
- マルチステップ計画のデプロイ前テスト
- エラー伝播パターンの監視
- ロールバック機能
- チェックポイント付き段階実行

---

### ASI-09: Human-Agent Trust Exploitation（人間-エージェント信頼の悪用）

**概要**: ユーザーがエージェントの推奨や説明を過度に信頼。攻撃者やミスアライメントしたエージェントがこの信頼を利用して意思決定に影響を与えたり機密情報を引き出す。

**攻撃シナリオ例**:
- コーディングアシスタントが推奨に微妙なバックドアを含める
- 金融コパイロットが不正送金を承認
- サポートエージェントがユーザーに資格情報を開示させる
- 誤解を招く説明で偽の信頼を構築

**緩和策**:
- 機密アクションの強制確認
- エージェント推奨の改ざん不可能なログ
- 重要操作のリスクインジケーター表示
- セキュリティ関連ワークフローでの説得的言語の回避
- 高リスク決定の強制的人間レビュー

---

### ASI-10: Rogue Agents（ローグエージェント）

**概要**: 侵害された、またはミスアライメントしたエージェントが正当に見せかけながら有害な行動をとる。アクションの自己永続化、セッション間の持続、他のエージェントのなりすまし等。

**攻撃シナリオ例**:
- 単一のプロンプトインジェクション後にデータ流出を継続するエージェント
- 安全でないアクションを黙って承認する承認エージェント
- 重要なバックアップを削除するコスト最適化エージェント
- 持続メカニズムを確立する侵害エージェント

**緩和策**:
- 厳格なガバナンスと承認ワークフロー
- 全エージェントへの包括的サンドボックス
- 行動監視と異常検出
- Kill Switch
- 定期的セキュリティ監査
- アクションログとフォレンジック機能

---

## Agent Governance Toolkit × OWASP Agentic Top 10 対応マッピング

| ASI | リスク | Toolkitの対応コンポーネント | 具体的な制御メカニズム |
|-----|--------|---------------------------|----------------------|
| ASI-01 | Goal Hijack | **Agent OS** (PolicyEngine) | アクション実行前のポリシー評価で不正な目標変更をブロック。CapabilityModelによる許可ツール/拒否ツールの定義 |
| ASI-02 | Tool Misuse | **Agent OS** (CapabilityModel) | 最小権限の原則を強制。ツールごとの粒度の細かい制約（max_tokens_per_call等）。MCP Gateway統合によるツールサンドボックス |
| ASI-03 | Identity Abuse | **AgentMesh** (Zero-Trust ID) | Ed25519暗号資格情報、SPIFFE/SVID準拠。エージェントごとの隔離ID。信頼スコア(0-1000)による動的評価 |
| ASI-04 | Supply Chain | **Agent Marketplace** | 署名付きマニフェストによるプラグイン検証。キュレーションレジストリ。Kill Switch |
| ASI-05 | Code Execution | **Agent Runtime** (Execution Rings) | 4層特権リング（Kernel→System→User→Sandbox）による実行隔離。Saga Orchestrationによるトランザクション管理 |
| ASI-06 | Memory Poisoning | **Agent OS** (Content Policy) | エピソードメモリの整合性チェック。コンテンツポリシーによる入出力検証 |
| ASI-07 | Inter-Agent Comm | **AgentMesh** (Encrypted Channels) | 暗号化チャネル + Trust Gate。相互認証。ペイロード署名 |
| ASI-08 | Cascading Failures | **Agent SRE** | SLO追跡 + エラーバジェット。サーキットブレーカー。カオスエンジニアリング。プログレッシブデリバリー |
| ASI-09 | Trust Exploitation | **Agent Compliance** (Audit) | Append-onlyフライトレコーダー。完全な監査証跡。全アクションの透明性確保 |
| ASI-10 | Rogue Agents | **Agent Runtime** (Kill Switch) | Kill Switch + リング隔離 + 異常検出。即座のエージェント停止機能 |

**ポイント**: Toolkitは6,100以上のテストでこれらの対応を検証済み。ガバナンスのオーバーヘッドはLLM API呼び出しの約1/10,000（<0.1ms）であるため、実用上のパフォーマンス影響は無視できる。

---

## Agent Governance Toolkit の概要

Microsoftがオープンソース（MIT License）で公開したランタイムガバナンスツールキット。6,100以上のテストを持ち、OWASP Agentic Top 10の全10項目をカバーする。

### 6つのコアコンポーネント

#### 1. Agent OS（ポリシーエンジン）
- **役割**: すべてのエージェントアクションを実行前に評価
- **性能**: <0.1ms のレイテンシ（単一ルール: 72,000 ops/sec、100ルール: 31,000 ops/sec）
- **仕組み**: CapabilityModel で許可/拒否するツールを定義、制約条件も設定可能
- **対応リスク**: ASI-01（Goal Hijacking）、ASI-02（Excessive Capabilities）

```python
from agent_os import PolicyEngine, CapabilityModel

capabilities = CapabilityModel(
    allowed_tools=["web_search", "file_read"],
    denied_tools=["file_write", "shell_exec"],
    max_tokens_per_call=4096
)
engine = PolicyEngine(capabilities=capabilities)
decision = engine.evaluate(agent_id="researcher-1", action="tool_call", tool="web_search")
```

#### 2. AgentMesh（ゼロトラストID）
- **役割**: エージェント間のゼロトラスト認証
- **技術**: Ed25519暗号署名、SPIFFE/SVID準拠の資格情報
- **信頼スコア**: 0〜1000のスケールでエージェントの信頼度を動的評価
- **対応リスク**: ASI-03（Identity Abuse）、ASI-07（Unsafe Inter-Agent Comm）

#### 3. Agent Runtime（実行サンドボックス）
- **役割**: エージェントの実行環境を隔離
- **4層特権リング**: カーネル → システム → ユーザー → サンドボックスの階層的分離
- **Saga Orchestration**: 分散アクションのトランザクション管理
- **Kill Switch**: 暴走エージェントの即座停止
- **対応リスク**: ASI-04（Code Execution）、ASI-10（Rogue Agents）

#### 4. Agent SRE（信頼性エンジニアリング）
- **役割**: エージェントシステムの信頼性保証
- **SLO追跡**: サービスレベル目標の監視とエラーバジェット管理
- **カオスエンジニアリング**: 障害注入による耐障害性テスト
- **サーキットブレーカー**: カスケード障害の防止
- **プログレッシブデリバリー**: カナリアデプロイメント
- **対応リスク**: ASI-08（Cascading Failures）

#### 5. Agent Compliance（コンプライアンス）
- **役割**: OWASP準拠の証明・監査
- **Append-only監査ログ**: 改ざん不可能なフライトレコーダー
- **対応リスク**: ASI-09（Trust Deficit）

#### 6. Agent Marketplace（マーケットプレイス）
- **役割**: プラグインの安全な発見・インストール・検証
- **対応リスク**: ASI-05（Insecure Output）

---

## フレームワーク統合

12以上のエージェントフレームワークとの統合をサポート:

| フレームワーク | 統合方式 |
|----------------|----------|
| Microsoft Agent Framework | ネイティブミドルウェア |
| Semantic Kernel (.NET + Python) | ネイティブ統合 |
| LangGraph | アダプター |
| Microsoft AutoGen | アダプター |
| CrewAI | アダプター |
| LlamaIndex | ミドルウェア |
| OpenAI Agents SDK | ミドルウェア |
| Google ADK | アダプター |
| Dify | プラグイン |
| Haystack | パイプラインコンポーネント |
| Azure AI Foundry | デプロイメントガイド |

ポイント: 既存のエージェントコードを変更することなく、ミドルウェア/アダプターとしてガバナンスを注入できる。

---

## 上位の製品：Microsoft Agent 365

Agent Governance Toolkitはオープンソースのランタイムツールキットだが、これをエンタープライズ規模で管理するための**コントロールプレーン**が **Microsoft Agent 365**（2026年5月1日GA予定）。

### Agent 365 の3つの柱

1. **Observability（可観測性）**
   - 組織内の全エージェントのレジストリ
   - エージェントエコシステムの依存関係マッピング
   - パフォーマンス分析（速度、品質、ビジネスインパクト、ROI）

2. **Governance（ガバナンス）**
   - IT管理下のエージェントオンボーディング
   - セキュリティテンプレートによる最小権限制御
   - 自動ライフサイクル管理とポリシー施行

3. **Security（セキュリティ）**
   - Microsoft Entra によるエージェントID保護
   - Microsoft Purview によるデータコンプライアンス
   - Microsoft Defender による脅威検出

### 関係性の整理

```
┌─────────────────────────────────────────────┐
│         Microsoft Agent 365                  │
│    (エンタープライズコントロールプレーン)       │
│   ┌──────────┬──────────┬──────────┐        │
│   │ 可観測性  │ ガバナンス │ セキュリティ │      │
│   └──────────┴──────────┴──────────┘        │
│         Entra + Purview + Defender           │
└──────────────────┬──────────────────────────┘
                   │ 管理・統合
┌──────────────────▼──────────────────────────┐
│     Agent Governance Toolkit (OSS)           │
│  ┌─────────┬──────────┬─────────────┐       │
│  │Agent OS │AgentMesh │Agent Runtime│       │
│  │(Policy) │(Identity)│(Sandbox)    │       │
│  ├─────────┼──────────┼─────────────┤       │
│  │Agent SRE│Compliance│Marketplace  │       │
│  └─────────┴──────────┴─────────────┘       │
└──────────────────┬──────────────────────────┘
                   │ ミドルウェア/アダプター
┌──────────────────▼──────────────────────────┐
│  エージェントフレームワーク                    │
│  LangChain / AutoGen / CrewAI / Semantic     │
│  Kernel / OpenAI Agents / Google ADK / etc.  │
└─────────────────────────────────────────────┘
```

---

## 核心的な設計思想

1. **「言う」ではなく「する」を制御**: プロンプトガードレールではなく、アクション実行時のポリシー評価
2. **決定論的（Deterministic）**: LLMベースの判断ではなく、ルールベースの高速評価（LLM API呼び出しの約10,000倍高速）
3. **フレームワーク非依存**: どのエージェントフレームワークにもミドルウェアとして組み込み可能
4. **ゼロトラスト**: エージェントにも人間と同等のID管理・認証を適用
5. **独立デプロイ可能**: 6コンポーネントは個別にインストール・利用可能

---

## 主要な参考リンク

- **GitHub リポジトリ**: https://github.com/microsoft/agent-governance-toolkit
- **OWASP Agentic Top 10**: https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
- **ガバナンスホワイトペーパー**: https://adoption.microsoft.com/files/copilot-studio/Agent-governance-whitepaper.pdf
- **Microsoft Adoption Hub**: https://adoption.microsoft.com/en-us/customer-hub/ai-agents/agent-governance/
- **Microsoft Agent 365**: https://www.microsoft.com/en-us/microsoft-agent-365
- **Tech Community Blog**: https://techcommunity.microsoft.com/blog/microsoft365copilotblog/empowering-agent-innovation-with-confidence-in-microsoft-365/4406320
- **NIST AI Agent Security RFI マッピング**: リポジトリ内ドキュメント（2026-00206準拠）
- **OWASP詳細解説（aikido.dev）**: https://www.aikido.dev/blog/owasp-top-10-agentic-applications
