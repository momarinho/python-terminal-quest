import sys
from typing import TextIO


def format_slo_row(service: str, requests: int, errors: int) -> str:
    """Format '<service:<16> | <requests:>7,> | <errors:>5,> | <success:>6.2%>'; 0 requests -> 100.00%; raise ValueError if invalid counts."""
    # TODO: validate requests >= 0, errors >= 0, errors <= requests (else raise ValueError)
    # TODO: compute success_rate (1.0 when requests == 0) and format with f-string specifiers
    return f"{service} {requests} {errors}"


def emit_slo_report(
    stdin_stream: TextIO | None = None,
    stdout_stream: TextIO | None = None,
) -> int:
    """Read 'service,requests,errors' lines from stdin_stream, write formatted rows to stdout_stream, and return row count."""
    in_s = stdin_stream if stdin_stream is not None else sys.stdin
    out_s = stdout_stream if stdout_stream is not None else sys.stdout
    # TODO: iterate non-empty lines, format each row, write to out_s, return row count
    _ = (in_s, out_s)
    return 0
