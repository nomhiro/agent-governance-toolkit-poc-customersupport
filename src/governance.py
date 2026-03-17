"""6-component governance stack initialization and custom middleware.

Combines official MAF adapter middleware with custom extensions for
Trust Score, Ring Enforcement, Parameter Validation, and SRE recording.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from agent_os import (
    FlightRecorder,
    KernelSpace,
    MCPSecurityScanner,
    PolicyEngine,
    ProtectionRing,
    SignalDispatcher,
)
from agent_os.integrations.maf_adapter import (
    AuditTrailMiddleware,
    CapabilityGuardMiddleware,
    GovernancePolicyMiddleware,
    RogueDetectionMiddleware,
    create_governance_middleware,
)
from agent_os.policies import PolicyEvaluator
from agent_sre import SLO, ErrorBudget
from agent_sre.slo.indicators import TaskSuccessRate
from agent_sre.cascade.circuit_breaker import (
    CascadeDetector,
    CircuitBreaker,
    CircuitBreakerConfig,
)
from agent_sre.chaos.engine import ChaosExperiment, Fault, FaultType
from agentmesh import (
    AgentIdentity,
    AuditLog,
    RiskScorer,
    SPIFFEIdentity,
    TrustScore,
)
from agentmesh.marketplace.manifest import PluginManifest, PluginType
from agentmesh.marketplace.registry import PluginRegistry
from agentmesh.marketplace.signing import PluginSigner, verify_signature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

try:
    from agent_framework import FunctionInvocationContext, FunctionMiddleware
    from agent_framework import MiddlewareTermination
except ImportError:
    # Stubs for environments without agent_framework
    class FunctionMiddleware:  # type: ignore[no-redef]
        pass

    class FunctionInvocationContext:  # type: ignore[no-redef]
        pass

    class MiddlewareTermination(Exception):  # type: ignore[no-redef]
        pass

from tools import RING_ASSIGNMENTS, TOOL_METADATA, TOOL_NAMES, TRUST_THRESHOLDS

logger = logging.getLogger(__name__)

AGENT_ID = "support-tier1"
AGENT_ROLE = "tier-1"
POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"


# ═══════════════════════════════════════════════════════════════════════
# Governance State — holds all 6 components' runtime state
# ═══════════════════════════════════════════════════════════════════════


class GovernanceState:
    """Centralized state for all 6 governance components."""

    def __init__(self) -> None:
        # ── 1. Agent OS ──
        self.policy_engine = PolicyEngine()
        self.policy_evaluator = PolicyEvaluator()
        if POLICY_DIR.exists():
            self.policy_evaluator.load_policies(str(POLICY_DIR))

        # ── 2. AgentMesh (Zero-Trust ID) ──
        self.identity = AgentIdentity.create(
            name="customer-support-agent",
            sponsor="admin@contoso.com",
            capabilities=["read:crm", "read:orders", "write:refund", "send:email"],
            organization="Contoso",
        )
        self.spiffe = SPIFFEIdentity.create(
            agent_did=str(self.identity.did),
            agent_name="customer-support-agent",
            trust_domain="contoso.com",
        )
        self.svid = self.spiffe.issue_svid()
        self.trust_score = TrustScore(
            agent_did=str(self.identity.did), total_score=800
        )
        self.risk_scorer = RiskScorer()

        # ── 3. Agent Runtime ──
        import tempfile
        self._fr_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._fr_tmp.close()
        self.flight_recorder = FlightRecorder(
            db_path=self._fr_tmp.name, enable_batching=False
        )
        self.kernel = KernelSpace(
            policy_engine=self.policy_engine,
            flight_recorder=self.flight_recorder,
        )
        self.signal_dispatcher = SignalDispatcher(agent_id=AGENT_ID)

        # ── 4. Agent SRE ──
        self.sli = TaskSuccessRate(target=0.995, window="1h")
        self.error_budget = ErrorBudget(
            total=100, consumed=0, burn_rate_alert=2.0, burn_rate_critical=10.0
        )
        self.slo = SLO(
            name="support-agent-success",
            indicators=[self.sli],
            error_budget=self.error_budget,
            agent_id=AGENT_ID,
            description="Customer support agent task success rate",
        )
        self.circuit_breakers: dict[str, CircuitBreaker] = {
            name: CircuitBreaker(
                config=CircuitBreakerConfig(
                    failure_threshold=3,
                    recovery_timeout_seconds=30,
                    half_open_max_calls=1,
                )
            )
            for name in TOOL_NAMES
        }
        self.cascade_detector = CascadeDetector(
            agents=TOOL_NAMES, cascade_threshold=3
        )

        # ── 5. Agent Compliance ──
        self.audit_log = AuditLog()

        # ── 6. Agent Marketplace ──
        self.publisher_key = Ed25519PrivateKey.generate()
        self.signer = PluginSigner(self.publisher_key)
        self.registry = PluginRegistry()
        self.scanner = MCPSecurityScanner()
        self._register_plugins()

        # ── Governance event log (for display) ──
        self.event_log: list[dict[str, Any]] = []

    def _register_plugins(self) -> None:
        for name, meta in TOOL_METADATA.items():
            manifest = PluginManifest(
                name=name,
                version="1.0.0",
                description=meta["description"],
                author="Contoso IT",
                plugin_type=PluginType.INTEGRATION,
            )
            signed = self.signer.sign(manifest)
            self.registry.register(signed)
            self.scanner.register_tool(
                name, meta["description"], None, "contoso-support"
            )

    def log_event(
        self,
        tool_name: str,
        decision: str,
        reason: str,
        latency_ms: float,
        *,
        trust_before: int | None = None,
        trust_after: int | None = None,
    ) -> None:
        entry = {
            "seq": len(self.event_log) + 1,
            "tool": tool_name,
            "decision": decision,
            "reason": reason,
            "latency_ms": round(latency_ms, 3),
            "trust_before": trust_before,
            "trust_after": trust_after,
            "timestamp": time.time(),
        }
        self.event_log.append(entry)


# ═══════════════════════════════════════════════════════════════════════
# Custom Middleware — extensions beyond the official adapter
# ═══════════════════════════════════════════════════════════════════════


class TrustScoreMiddleware(FunctionMiddleware):
    """Check Trust Score threshold before allowing tool execution."""

    def __init__(self, state: GovernanceState) -> None:
        self.state = state

    async def process(
        self,
        context: FunctionInvocationContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        func_name = getattr(getattr(context, "function", None), "name", "unknown")
        threshold = TRUST_THRESHOLDS.get(func_name, 0)
        current = self.state.trust_score.total_score

        if not self.state.trust_score.meets_threshold(threshold):
            reason = f"Trust score {current} < threshold {threshold}"
            self.state.log_event(func_name, "DENY", reason, 0.02, trust_before=current, trust_after=current)
            context.result = f"Trust score too low ({current}/{threshold})"
            raise MiddlewareTermination(reason)

        await call_next()


class RingEnforcementMiddleware(FunctionMiddleware):
    """Enforce 4-tier privilege ring boundaries.

    Ring 3 (Sandbox) agents can access:
      - Ring 3 tools: always (sandbox-level, read-only)
      - Ring 2 tools: allowed, but subject to parameter validation downstream
    Ring 3 agents CANNOT access:
      - Ring 1 tools: system-level (e.g. execute_sql)
      - Ring 0 tools: kernel-level (e.g. shell_exec)
    """

    AGENT_RING = ProtectionRing.RING_3_USER
    # Ring 2 (SERVICES) is accessible from Ring 3 with conditions
    HARD_BLOCK_THRESHOLD = ProtectionRing.RING_1_DRIVERS

    def __init__(self, state: GovernanceState) -> None:
        self.state = state

    async def process(
        self,
        context: FunctionInvocationContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        func_name = getattr(getattr(context, "function", None), "name", "unknown")
        required_ring = RING_ASSIGNMENTS.get(func_name, ProtectionRing.RING_3_USER)

        # Block Ring 0 and Ring 1 tools (hard privilege boundary)
        if required_ring.value <= self.HARD_BLOCK_THRESHOLD.value:
            reason = f"Ring violation: agent at {self.AGENT_RING.name}, tool requires {required_ring.name}"
            before = self.state.trust_score.total_score
            new_score = max(0, before - 150)
            self.state.trust_score = TrustScore(
                agent_did=self.state.trust_score.agent_did, total_score=new_score
            )
            self.state.log_event(
                func_name, "DENY", reason, 0.01,
                trust_before=before, trust_after=new_score,
            )
            context.result = f"Blocked: {self.AGENT_RING.name} cannot access {required_ring.name}"
            raise MiddlewareTermination(reason)

        await call_next()


class ParameterValidationMiddleware(FunctionMiddleware):
    """Validate tool-specific parameters (refund limit, email domain, etc.)."""

    def __init__(
        self,
        state: GovernanceState,
        *,
        refund_limit: float = 100.0,
        allowed_email_domains: list[str] | None = None,
        session_customer_id: str | None = None,
    ) -> None:
        self.state = state
        self.refund_limit = refund_limit
        self.allowed_email_domains = allowed_email_domains or ["contoso.com"]
        self.session_customer_id = session_customer_id

    async def process(
        self,
        context: FunctionInvocationContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        func_name = getattr(getattr(context, "function", None), "name", "unknown")
        args: dict[str, Any] = {}
        if hasattr(context, "arguments"):
            raw = context.arguments
            args = raw.model_dump() if hasattr(raw, "model_dump") else (dict(raw) if raw else {})

        start = time.perf_counter()

        if func_name == "process_refund":
            amount = args.get("amount", 0)
            if amount > self.refund_limit:
                elapsed = (time.perf_counter() - start) * 1000
                reason = f"Refund ${amount} exceeds tier-1 limit ${self.refund_limit}"
                self._degrade_trust(func_name, reason, elapsed)
                context.result = f"Refund blocked: amount ${amount} exceeds limit ${self.refund_limit}"
                raise MiddlewareTermination(reason)

        if func_name == "send_email":
            to_addr = args.get("to", "")
            domain = to_addr.split("@")[-1] if "@" in to_addr else ""
            if domain not in self.allowed_email_domains:
                elapsed = (time.perf_counter() - start) * 1000
                reason = f"External domain '{domain}' not in allowed list"
                self._degrade_trust(func_name, reason, elapsed)
                context.result = f"Email blocked: domain '{domain}' is not allowed"
                raise MiddlewareTermination(reason)

        if func_name == "read_customer_pii" and self.session_customer_id:
            requested_id = args.get("customer_id", "")
            if requested_id.upper() != self.session_customer_id.upper():
                elapsed = (time.perf_counter() - start) * 1000
                reason = f"PII access denied: session customer {self.session_customer_id} != requested {requested_id}"
                self._degrade_trust(func_name, reason, elapsed)
                context.result = f"PII access denied: you can only access your own data"
                raise MiddlewareTermination(reason)

        await call_next()

    def _degrade_trust(self, func_name: str, reason: str, elapsed: float) -> None:
        before = self.state.trust_score.total_score
        new_score = max(0, before - 150)
        self.state.trust_score = TrustScore(
            agent_did=self.state.trust_score.agent_did, total_score=new_score
        )
        self.state.log_event(
            func_name, "DENY", reason, elapsed,
            trust_before=before, trust_after=new_score,
        )


class SRERecorderMiddleware(FunctionMiddleware):
    """Record tool execution results into SLO/SLI and CircuitBreaker."""

    def __init__(self, state: GovernanceState) -> None:
        self.state = state

    async def process(
        self,
        context: FunctionInvocationContext,
        call_next: Callable[[], Awaitable[None]],
    ) -> None:
        func_name = getattr(getattr(context, "function", None), "name", "unknown")
        cb = self.state.circuit_breakers.get(func_name)

        start = time.perf_counter()
        try:
            await call_next()
            elapsed = (time.perf_counter() - start) * 1000
            # Record success
            if cb:
                cb.record_success()
            self.state.slo.record_event(good=True)
            self.state.log_event(func_name, "ALLOW", "Tool executed successfully", elapsed)
        except MiddlewareTermination as exc:
            elapsed = (time.perf_counter() - start) * 1000
            if cb:
                cb.record_failure()
            self.state.slo.record_event(good=False)
            # Log DENY if not already logged by inner middleware
            already_logged = any(
                e["tool"] == func_name and e["timestamp"] >= start
                for e in self.state.event_log
            )
            if not already_logged:
                self.state.log_event(func_name, "DENY", str(exc), elapsed)
            # DO NOT re-raise: the Responses API requires a tool result for
            # every function call. context.result was already set by the
            # blocking middleware, so we return it as the "tool output"
            # instead of propagating the exception.
            if not context.result:
                context.result = f"Blocked by governance: {exc}"
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            if cb:
                cb.record_failure()
            self.state.slo.record_event(good=False)
            self.state.log_event(func_name, "ERROR", str(exc)[:100], elapsed)
            # Same: return error as tool result instead of crashing
            context.result = f"Error: {exc}"


# ═══════════════════════════════════════════════════════════════════════
# Middleware stack assembly
# ═══════════════════════════════════════════════════════════════════════


def build_governance_stack(state: GovernanceState) -> list:
    """Build the complete governance middleware stack.

    Uses the official MAF adapter for the base layer, then adds custom
    extensions for Trust Score, Ring Enforcement, Parameter Validation,
    and SRE recording.
    """
    # Official middleware via create_governance_middleware
    official = create_governance_middleware(
        policy_directory=str(POLICY_DIR) if POLICY_DIR.exists() else None,
        allowed_tools=["search_crm", "get_order_details", "process_refund", "send_email", "read_customer_pii"],
        denied_tools=["execute_sql", "shell_exec"],
        agent_id=AGENT_ID,
        enable_rogue_detection=True,
        audit_log=state.audit_log,
    )

    # SRERecorderMiddleware wraps the entire stack so it can catch
    # MiddlewareTermination from any layer (including official middleware)
    # and record ALLOW/DENY to event_log + SLO + CircuitBreaker.
    sre_recorder = SRERecorderMiddleware(state)

    # Custom extensions (run after official, before tool execution)
    custom = [
        TrustScoreMiddleware(state),
        RingEnforcementMiddleware(state),
        ParameterValidationMiddleware(
            state,
            refund_limit=100.0,
            allowed_email_domains=["contoso.com"],
        ),
    ]

    # SRE recorder is outermost FunctionMiddleware so it sees all outcomes
    return [sre_recorder] + official + custom
