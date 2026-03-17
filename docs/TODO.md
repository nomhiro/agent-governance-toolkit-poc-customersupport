# 実装TODOリスト

## 凡例
- サイズ: S (小: 単一関数/設定), M (中: モジュール1つ), L (大: 複数モジュール連携)
- 依存: 先に完了すべきタスク番号

---

## Phase B-1: プロジェクトセットアップ

- [x] **T01** [S] `pyproject.toml` 作成
- [x] **T02** [S] `.env.sample` 作成
- [x] **T03** [S] `src/config.py` 作成
- [ ] **T04** [S] `uv init` + `uv sync` で環境構築・動作確認

## Phase B-2: モックデータ + ツール定義

- [x] **T05** [S] `src/mock_data.py` 作成 — 顧客5名、注文10件
- [x] **T06** [M] `src/tools.py` 作成 — 7つの `@ai_function` 付きツール + メタデータ

## Phase B-3: 6コンポーネント初期化 + ミドルウェア

- [x] **T07** [S] `policies/default.yaml` 作成
- [x] **T08** [L] `src/governance.py` 作成 — GovernanceState + create_governance_middleware()
- [x] **T09** [M] AgentMesh初期化 (AgentIdentity, SPIFFEIdentity, TrustScore, RiskScorer)
- [x] **T10** [M] Agent Runtime初期化 (KernelSpace, SignalDispatcher, RING_ASSIGNMENTS)
- [x] **T11** [M] Agent SRE初期化 (TaskSuccessRate, SLO, ErrorBudget, CircuitBreaker, CascadeDetector)
- [x] **T12** [M] Agent Marketplace初期化 (PluginManifest, PluginSigner, PluginRegistry, MCPSecurityScanner)
- [x] **T13** [M] TrustScoreMiddleware (FunctionMiddleware)
- [x] **T14** [M] RingEnforcementMiddleware (FunctionMiddleware)
- [x] **T15** [M] ParameterValidationMiddleware (FunctionMiddleware)
- [x] **T16** [M] SRERecorderMiddleware (FunctionMiddleware)

## Phase B-4: 表示レイヤー

- [x] **T17** [L] `src/display.py` 作成 — 全16コマンドの表示関数 + ガバナンスストリップ

## Phase B-5: 対話型REPL

- [x] **T18** [L] `src/demo_repl.py` 作成 — --governed フラグ + 16スラッシュコマンド

## Phase B-6: 動作確認

- [ ] **T19** [M] ガバナンスなしモードの動作確認（Azure接続テスト）
- [ ] **T20** [M] ガバナンスありモードの動作確認（攻撃シナリオS1-S7）
- [ ] **T21** [M] 全スラッシュコマンドの動作確認 — ローカルテスト済み ✓
- [ ] **T22** [S] ブログ用スクリーンショット取得

## 実装中に発見したAPI差異

- `@tool` → `@ai_function` (agent_frameworkの実際のデコレータ名)
- `FunctionMiddleware.process(self, context, next)` で `next(context)` を呼ぶ（`call_next()` ではない）
- `MiddlewareTermination` → `MiddlewareException` (agent_framework._middleware)
- `AgentContext` → `AgentRunContext`
- `SLI` は抽象クラス → `TaskSuccessRate` を使用
- `FlightRecorder` は `:memory:` 不可 → 一時ファイルを使用
- `PluginManifest` に `author` フィールドが必須
- `AgentIdentity.sponsor` → `AgentIdentity.sponsor_email`
- `ChaosExperiment.calculate_resilience()` に引数が必要
- `ResilienceScore` に `.score`/`.grade` はなく `.overall`/`.passed`
