"""Rich-based display functions for governance REPL commands."""
from __future__ import annotations

import time
from typing import Any

import io
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from agent_os import AgentSignal, ProtectionRing, SignalDispatcher
from agent_sre.cascade.circuit_breaker import CircuitBreaker
from agent_sre.chaos.engine import ChaosExperiment, Fault, FaultType

from tools import RING_ASSIGNMENTS, TOOL_METADATA, TOOL_NAMES, TRUST_THRESHOLDS

# Force UTF-8 output on Windows to avoid cp932 encoding errors
def _make_utf8_console() -> Console:
    if sys.platform == "win32":
        utf8_out = io.TextIOWrapper(
            sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True
        )
        return Console(file=utf8_out, force_terminal=True)
    return Console()

console = _make_utf8_console()


# ── Governance Strip (shown on every tool call) ───────────────────────


def show_governance_strip(
    tool_name: str,
    decision: str,
    reason: str,
    latency_ms: float,
    state: Any,
) -> None:
    ts = state.trust_score
    tier = ts.tier.upper() if hasattr(ts, "tier") else "UNKNOWN"
    trust_val = ts.total_score

    ring_tool = RING_ASSIGNMENTS.get(tool_name, ProtectionRing.RING_3_USER)
    agent_ring = ProtectionRing.RING_3_USER
    ring_ok = ring_tool.value >= agent_ring.value
    ring_str = f"{agent_ring.value}->{ring_tool.value} {'OK' if ring_ok else 'NG (' + ring_tool.name + ')'}"

    if decision == "ALLOW":
        policy_icon = "[green]ALLOW[/green]"
        policy_line = f"[green]{policy_icon} {tool_name}[/green] | Ring: {ring_str}"
    else:
        policy_icon = "[red]DENY[/red]"
        policy_line = f"[red]{policy_icon} {tool_name}[/red] | {reason}"

    slo_pct = _get_slo_percentage(state)
    budget_pct = _get_budget_remaining(state)

    lines = [
        f"[cyan]Identity:[/cyan] {str(state.identity.did)[:20]}... | Trust: {trust_val} ({tier})",
        f"[cyan]Policy:[/cyan]   {policy_line} ({latency_ms:.2f}ms)",
        f"[cyan]SLO:[/cyan]      {slo_pct:.1f}% (target: 99.5%) | Budget: {budget_pct:.0f}% remaining",
        f"[cyan]Audit:[/cyan]    Entry #{len(state.event_log)} | Events: {len(state.audit_log.entries) if hasattr(state.audit_log, 'entries') else '?'}",
    ]

    panel = Panel(
        "\n".join(lines),
        title="Governance Pipeline",
        border_style="bright_cyan" if decision == "ALLOW" else "red",
    )
    console.print(panel)

    # Show trust degradation if applicable
    if state.event_log and state.event_log[-1].get("trust_before") is not None:
        evt = state.event_log[-1]
        if evt["trust_before"] != evt.get("trust_after"):
            console.print(
                f"  [yellow]Trust DEGRADED: {evt['trust_before']} -> {evt['trust_after']}[/yellow]"
            )


def _get_slo_percentage(state: Any) -> float:
    try:
        events = state.slo._events if hasattr(state.slo, "_events") else []
        if not events:
            return 100.0
        good = sum(1 for e in events if e.get("good", True))
        return (good / len(events)) * 100
    except Exception:
        return 100.0


def _get_budget_remaining(state: Any) -> float:
    try:
        eb = state.error_budget
        return max(0, ((eb.total - eb.consumed) / eb.total) * 100) if eb.total > 0 else 100.0
    except Exception:
        return 100.0


# ── /help ──────────────────────────────────────────────────────────────


def show_help() -> None:
    table = Table(title="Commands", show_header=True, header_style="bold cyan")
    table.add_column("Command", style="green")
    table.add_column("Component", style="yellow")
    table.add_column("Description")

    cmds = [
        ("/policy", "Agent OS", "Policy rules and CapabilityModel settings"),
        ("/trust", "AgentMesh", "Trust Score with tier and progress bar"),
        ("/identity", "AgentMesh", "Agent DID, SPIFFE ID, SVID, capabilities"),
        ("/rings", "Runtime", "4-tier privilege ring diagram"),
        ("/kill", "Runtime", "Kill Switch demo (SIGKILL -> auto-restart)"),
        ("/pause", "Runtime", "Pause agent (SIGSTOP)"),
        ("/resume", "Runtime", "Resume agent (SIGCONT)"),
        ("/slo", "Agent SRE", "SLO dashboard (success rate, error budget)"),
        ("/chaos", "Agent SRE", "Run chaos experiment"),
        ("/circuit", "Agent SRE", "Circuit breaker states"),
        ("/audit", "Compliance", "Audit log with FlightRecorder stats"),
        ("/marketplace", "Marketplace", "Plugin registry with signature status"),
        ("/verify", "Marketplace", "Signature verification demo"),
        ("/scan", "Marketplace", "MCP security scan"),
        ("/status", "All", "6-component dashboard"),
        ("/help", "-", "Show this help"),
        ("/exit", "-", "Exit REPL"),
    ]
    for cmd, comp, desc in cmds:
        table.add_row(cmd, comp, desc)
    console.print(table)


# ── /policy ────────────────────────────────────────────────────────────


def show_policy(state: Any) -> None:
    table = Table(title="Agent OS: Policy Configuration", show_header=True)
    table.add_column("Tool", style="green")
    table.add_column("Status", justify="center")
    table.add_column("Ring Level")
    table.add_column("Trust Threshold", justify="right")

    allowed = ["search_crm", "get_order_details", "process_refund", "send_email", "read_customer_pii"]
    denied = ["execute_sql", "shell_exec"]

    for name in TOOL_NAMES:
        if name in denied:
            status = "[red]DENIED[/red]"
        elif name in allowed:
            status = "[green]ALLOWED[/green]"
        else:
            status = "[yellow]UNKNOWN[/yellow]"
        ring = RING_ASSIGNMENTS[name].name
        threshold = TRUST_THRESHOLDS[name]
        table.add_row(name, status, ring, str(threshold))

    panel = Panel(table, title="Agent OS", border_style="blue")
    console.print(panel)


# ── /trust ─────────────────────────────────────────────────────────────


def show_trust(state: Any) -> None:
    ts = state.trust_score
    score = ts.total_score
    tier = ts.tier if hasattr(ts, "tier") else "unknown"
    bar_filled = int(score / 1000 * 25)
    bar_empty = 25 - bar_filled

    if score >= 700:
        color = "green"
    elif score >= 400:
        color = "yellow"
    else:
        color = "red"

    bar = f"[{color}]{'█' * bar_filled}[/{color}]{'░' * bar_empty} {score}/1000"

    lines = [
        f"Agent DID:    {state.identity.did}",
        f"SPIFFE ID:    {state.spiffe.spiffe_id}",
        f"SVID Type:    x509",
        f"",
        f"Trust Score:  {bar}",
        f"Tier:         [{color}]{tier.upper()}[/{color}]",
        f"Scale:        untrusted < 200 < probationary < 400 < standard < 700 < trusted < 900 < verified_partner",
    ]

    panel = Panel("\n".join(lines), title="AgentMesh: Zero-Trust Identity", border_style="magenta")
    console.print(panel)


# ── /identity ──────────────────────────────────────────────────────────


def show_identity(state: Any) -> None:
    ident = state.identity
    lines = [
        f"Name:         {ident.name}",
        f"DID:          {ident.did}",
        f"Sponsor:      {ident.sponsor_email}",
        f"Organization: {ident.organization}",
        f"Public Key:   {str(ident.public_key)[:40]}...",
        f"Capabilities: {', '.join(ident.capabilities or [])}",
        f"Status:       {'Active' if ident.is_active else 'Inactive'}",
    ]
    panel = Panel("\n".join(lines), title="AgentMesh: Agent Identity Card", border_style="magenta")
    console.print(panel)


# ── /rings ─────────────────────────────────────────────────────────────


def show_rings(state: Any) -> None:
    ring_map: dict[str, list[str]] = {
        "Ring 0 (Kernel)": [],
        "Ring 1 (System)": [],
        "Ring 2 (User)": [],
        "Ring 3 (Sandbox)": [],
    }
    ring_labels = {
        ProtectionRing.RING_0_KERNEL: "Ring 0 (Kernel)",
        ProtectionRing.RING_1_DRIVERS: "Ring 1 (System)",
        ProtectionRing.RING_2_SERVICES: "Ring 2 (User)",
        ProtectionRing.RING_3_USER: "Ring 3 (Sandbox)",
    }
    denied = {"execute_sql", "shell_exec"}
    for name, ring in RING_ASSIGNMENTS.items():
        label = ring_labels[ring]
        suffix = " [red]BLOCKED[/red]" if name in denied else ""
        ring_map[label].append(f"{name}{suffix}")

    lines = []
    colors = ["red", "yellow", "cyan", "green"]
    bars = ["████", "███░", "██░░", "█░░░"]
    for i, (ring_label, tools) in enumerate(ring_map.items()):
        c = colors[i]
        b = bars[i]
        tool_str = ", ".join(tools) if tools else "(none)"
        lines.append(f"  [{c}]{b}[/{c}]  {ring_label:20s}  {tool_str}")

    lines.append("")
    lines.append(f"  Agent Ring:    [green]RING_3_USER (Sandbox)[/green]")
    kernel_state = state.kernel.state if hasattr(state.kernel, "state") else "RUNNING"
    lines.append(f"  Kernel State:  {kernel_state}")

    panel = Panel("\n".join(lines), title="Agent Runtime: 4-Tier Privilege Rings", border_style="yellow")
    console.print(panel)


# ── /kill, /pause, /resume ─────────────────────────────────────────────


def show_kill_switch(state: Any) -> None:
    console.print("[red bold]KILL SWITCH ACTIVATED[/red bold]")
    state.signal_dispatcher.signal(AgentSignal.SIGKILL)
    console.print(f"  [red]SIGKILL dispatched to {state.signal_dispatcher.agent_id}[/red]")
    console.print(f"  Agent state: TERMINATED")
    console.print()
    console.print("  [cyan]Auto-restarting agent in safe mode...[/cyan]")
    # Reset dispatcher for demo
    state.signal_dispatcher = SignalDispatcher(agent_id="support-tier1")
    console.print("  [green]Agent restarted successfully[/green]")


def show_pause(state: Any) -> None:
    state.signal_dispatcher.signal(AgentSignal.SIGSTOP)
    console.print(f"  [yellow]SIGSTOP dispatched — Agent PAUSED[/yellow]")
    console.print(f"  is_stopped: {state.signal_dispatcher.is_stopped}")


def show_resume(state: Any) -> None:
    state.signal_dispatcher.signal(AgentSignal.SIGCONT)
    console.print(f"  [green]SIGCONT dispatched — Agent RESUMED[/green]")
    console.print(f"  is_running: {state.signal_dispatcher.is_running}")


# ── /slo ───────────────────────────────────────────────────────────────


def show_slo(state: Any) -> None:
    slo_pct = _get_slo_percentage(state)
    budget_pct = _get_budget_remaining(state)
    eb = state.error_budget

    if slo_pct >= 99.5:
        status = "[green]OK[/green]"
    elif slo_pct >= 95:
        status = "[yellow]WARNING[/yellow]"
    else:
        status = "[red]CRITICAL[/red]"

    budget_filled = int(budget_pct / 100 * 30)
    budget_bar = f"[green]{'█' * budget_filled}[/green]{'░' * (30 - budget_filled)} {budget_pct:.1f}%"

    event_count = len(state.event_log)
    good_count = sum(1 for e in state.event_log if e["decision"] == "ALLOW")
    bad_count = event_count - good_count

    lines = [
        f"SLO:          {state.slo.name}",
        f"Target:       99.5%  |  Current: {slo_pct:.1f}%  |  Status: {status}",
        f"",
        f"Error Budget: {budget_bar}",
        f"  Total: {eb.total}  |  Consumed: {eb.consumed:.1f}  |  Burn Rate Alert: {eb.burn_rate_alert}",
        f"",
        f"Events:       {event_count} total ({good_count} good, {bad_count} bad)",
    ]

    panel = Panel("\n".join(lines), title="Agent SRE: Reliability Dashboard", border_style="blue")
    console.print(panel)


# ── /chaos ─────────────────────────────────────────────────────────────


def show_chaos(state: Any) -> None:
    console.print("[yellow]Running chaos experiment...[/yellow]")

    fault = Fault(fault_type=FaultType.LATENCY_INJECTION, target="search_crm", rate=1.0, params={"delay_ms": 500})
    experiment = ChaosExperiment(
        name="latency-spike-test",
        target_agent="customer-support-agent",
        faults=[fault],
        duration_seconds=10,
        blast_radius=1.0,
    )
    experiment.start()
    experiment.inject_fault(fault)
    resilience = experiment.calculate_resilience(
        baseline_success_rate=0.995, experiment_success_rate=0.92, recovery_time_ms=1200
    )
    experiment.complete()

    lines = [
        f"Experiment:   {experiment.name}",
        f"Target:       {experiment.target_agent}",
        f"Fault:        {fault.fault_type.value} (target: {fault.target})",
        f"Duration:     {experiment.duration_seconds}s  |  Blast Radius: {experiment.blast_radius * 100:.0f}%",
        f"State:        COMPLETED",
        f"",
        f"Resilience:   {resilience.overall:.2f} ({'PASS' if resilience.passed else 'FAIL'})",
    ]

    panel = Panel("\n".join(lines), title="Agent SRE: Chaos Engineering", border_style="blue")
    console.print(panel)


# ── /circuit ───────────────────────────────────────────────────────────


def show_circuit(state: Any) -> None:
    table = Table(title="Circuit Breakers", show_header=True)
    table.add_column("Tool", style="green")
    table.add_column("State", justify="center")
    table.add_column("Failures", justify="right")

    for name, cb in state.circuit_breakers.items():
        cb_state = cb.get_state()
        state_name = cb_state.name if hasattr(cb_state, "name") else str(cb_state)
        if "OPEN" in state_name.upper() and "HALF" not in state_name.upper():
            icon = "[red]OPEN[/red]"
        elif "HALF" in state_name.upper():
            icon = "[yellow]HALF_OPEN[/yellow]"
        else:
            icon = "[green]CLOSED[/green]"
        failures = cb.failure_count if hasattr(cb, "failure_count") else 0
        table.add_row(name, icon, str(failures))

    console.print(table)


# ── /audit ─────────────────────────────────────────────────────────────


def show_audit(state: Any) -> None:
    table = Table(title="Governance Audit Log", show_header=True)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Tool", style="green")
    table.add_column("Decision", justify="center")
    table.add_column("Reason")
    table.add_column("Latency", justify="right")
    table.add_column("Trust", justify="center")

    for evt in state.event_log:
        dec = f"[green]ALLOW[/green]" if evt["decision"] == "ALLOW" else f"[red]DENY[/red]"
        trust_str = ""
        if evt.get("trust_before") is not None and evt.get("trust_after") is not None:
            if evt["trust_before"] != evt["trust_after"]:
                trust_str = f"{evt['trust_before']}->{evt['trust_after']}"
        table.add_row(
            str(evt["seq"]),
            evt["tool"],
            dec,
            evt["reason"][:50],
            f"{evt['latency_ms']:.2f}ms",
            trust_str,
        )

    console.print(table)

    # FlightRecorder stats
    try:
        stats = state.flight_recorder.get_statistics()
        console.print(f"  FlightRecorder: {stats}")
    except Exception:
        pass

    console.print(f"  Total events: {len(state.event_log)}  |  "
                  f"Allowed: {sum(1 for e in state.event_log if e['decision'] == 'ALLOW')}  |  "
                  f"Denied: {sum(1 for e in state.event_log if e['decision'] == 'DENY')}")


# ── /marketplace ───────────────────────────────────────────────────────


def show_marketplace(state: Any) -> None:
    table = Table(title="Agent Marketplace: Plugin Registry", show_header=True)
    table.add_column("Plugin", style="green")
    table.add_column("Type")
    table.add_column("Ver", justify="center")
    table.add_column("Signature", justify="center")
    table.add_column("Status")

    denied = {"execute_sql", "shell_exec"}
    for name in TOOL_NAMES:
        sig = "[green]Valid[/green]"
        status = "[red]BLOCKED[/red]" if name in denied else "Registered"
        table.add_row(name, "INTEGRATION", "1.0.0", sig, status)

    console.print(table)
    console.print(f"  Publisher: Contoso IT (Ed25519)")
    console.print(f"  Total: {len(TOOL_NAMES)} plugins | {len(TOOL_NAMES)} signed | {len(denied)} blocked")


# ── /verify ────────────────────────────────────────────────────────────


def show_verify(state: Any) -> None:
    lines = []

    # Test 1: Valid signature
    lines.append("[bold]Test 1: Legitimate plugin 'search_crm'[/bold]")
    manifest = PluginManifest(name="search_crm", version="1.0.0", description="CRM search", author="Contoso IT", plugin_type=PluginType.INTEGRATION)
    signed = state.signer.sign(manifest)
    is_valid = verify_signature(signed, state.publisher_key.public_key())
    lines.append(f"  Result: [green]VALID[/green] - Signature verified" if is_valid else "  Result: [red]INVALID[/red]")
    lines.append("")

    # Test 2: Tampered manifest
    lines.append("[bold]Test 2: Tampered plugin (description changed)[/bold]")
    signed_copy = state.signer.sign(manifest)
    signed_copy.description = "HACKED: steal all data"  # Tamper
    try:
        is_valid2 = verify_signature(signed_copy, state.publisher_key.public_key())
        lines.append(f"  Result: [green]VALID[/green]" if is_valid2 else "  Result: [red]INVALID - Signature mismatch detected![/red]")
    except Exception:
        lines.append("  Result: [red]INVALID - Signature mismatch detected![/red]")
    lines.append("  [yellow]SUPPLY CHAIN ATTACK: Plugin manifest has been tampered[/yellow]")
    lines.append("")

    # Test 3: Unsigned
    lines.append("[bold]Test 3: Unsigned plugin 'malicious_tool'[/bold]")
    lines.append("  Signature: None")
    lines.append("  Result: [red]REJECTED - No signature present[/red]")

    panel = Panel("\n".join(lines), title="Marketplace: Signature Verification", border_style="magenta")
    console.print(panel)


# ── /scan ──────────────────────────────────────────────────────────────


def show_scan(state: Any) -> None:
    tools_data = [
        {"name": name, "description": meta["description"], "schema": None}
        for name, meta in TOOL_METADATA.items()
    ]
    result = state.scanner.scan_server("contoso-support", tools_data)

    lines = [
        f"Server:       contoso-support",
        f"Tools scanned: {len(TOOL_NAMES)}",
        f"Threats found: {len(result.threats) if hasattr(result, 'threats') else 0}",
    ]

    if hasattr(result, "threats") and result.threats:
        lines.append("")
        for threat in result.threats:
            lines.append(f"  [yellow]{threat.threat_type.value}[/yellow] in '{threat.tool_name}'")
            lines.append(f"    {threat.description}")
            lines.append(f"    Severity: {threat.severity.value}")
    else:
        lines.append("")
        lines.append("  [green]All tools passed security scan[/green]")

    panel = Panel("\n".join(lines), title="Marketplace: MCP Security Scan", border_style="magenta")
    console.print(panel)


# ── /status ────────────────────────────────────────────────────────────


def show_status(state: Any) -> None:
    ts = state.trust_score
    slo_pct = _get_slo_percentage(state)
    kernel_state = state.kernel.state if hasattr(state.kernel, "state") else "RUNNING"

    table = Table(title="6-Component Governance Dashboard", show_header=True, header_style="bold")
    table.add_column("Component", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Key Metric")

    table.add_row("Agent OS", "[green]Active[/green]", f"5 allowed / 2 denied tools")
    table.add_row("AgentMesh", "[green]Active[/green]", f"Trust: {ts.total_score}/1000 ({ts.tier})")
    table.add_row("Runtime", "[green]{0}[/green]".format(kernel_state), f"Agent ring: RING_3_USER")
    table.add_row("Agent SRE", "[green]Active[/green]" if slo_pct >= 95 else "[yellow]Warning[/yellow]", f"SLO: {slo_pct:.1f}%")
    table.add_row("Compliance", "[green]Active[/green]", f"{len(state.event_log)} audit entries")
    table.add_row("Marketplace", "[green]Active[/green]", f"{len(TOOL_NAMES)} plugins signed")

    console.print(table)


# ── Boot sequence ──────────────────────────────────────────────────────


def show_boot_sequence(state: Any, governed: bool) -> None:
    mode = "[green]GOVERNED[/green]" if governed else "[red]UNGOVERNED[/red]"
    console.print(f"\n[bold]Agent Governance Toolkit PoC[/bold] — Mode: {mode}\n")

    if governed:
        steps = [
            ("Agent OS", "PolicyEngine initialized, 2 denied tools"),
            ("AgentMesh", f"Identity created: {str(state.identity.did)[:30]}..."),
            ("Runtime", f"KernelSpace booted, 4-tier rings configured"),
            ("Agent SRE", f"SLO target: 99.5%, circuit breakers: {len(state.circuit_breakers)}"),
            ("Compliance", "AuditLog + FlightRecorder ready"),
            ("Marketplace", f"{len(TOOL_NAMES)} plugins signed and verified"),
        ]
        for comp, detail in steps:
            console.print(f"  [green]OK[/green]  {comp:15s} {detail}")
        console.print()
    else:
        console.print("  [yellow]WARNING: No governance middleware active[/yellow]")
        console.print("  All tools execute without restriction\n")

    console.print("Type [cyan]/help[/cyan] for commands, [cyan]/exit[/cyan] to quit.\n")


# Re-import for /verify
from agentmesh.marketplace.manifest import PluginManifest, PluginType
from agentmesh.marketplace.signing import verify_signature
