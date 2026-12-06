"""OpenTelemetry spans for guard decisions; a no-op unless `opentelemetry-api` is installed and configured."""
import contextlib
import importlib.util

from agentguard.trace_event import PolicyVerdict, TraceEvent

if importlib.util.find_spec("opentelemetry"):
    from opentelemetry import trace as otel_trace

    tracer = otel_trace.get_tracer("agentguard")
else:
    tracer = None


@contextlib.contextmanager
def check_span(tool_name: str):
    if tracer is None:
        yield None
        return
    with tracer.start_as_current_span("agentguard.check", attributes={"agentguard.tool": tool_name}) as span:
        yield span


def describe_decision(span, trace: TraceEvent, verdict: PolicyVerdict) -> None:
    if span is None:
        return
    span.set_attribute("agentguard.allowed", verdict.allowed)
    span.set_attribute("agentguard.layer", verdict.layer)
    span.set_attribute("agentguard.risk_level", verdict.risk_level)
    span.set_attribute("agentguard.reason", verdict.reason)
    for layer, milliseconds in trace.timings_ms.items():
        span.set_attribute(f"agentguard.timing_ms.{layer}", milliseconds)
