# /// script
# requires-python = ">=3.10"
# dependencies = ["tiktoken==0.12.0"]
# ///
"""Real end-to-end Worker evaluation for Ligong (wall-clock latency, concurrency overlap, objective quality).

Creates a realistic multi-module Python service repository + incident dataset in a temporary
directory, runs REAL `ligong run` / `ligong batch` tasks backed by `qodercli`, and measures:
  1. Real Worker wall-clock duration & batch concurrency overlap (`sum(worker_durations) / batch_wall`)
  2. Objective completion quality (hidden acceptance tests, per-module bug grading, structured JSON incident metrics)
  3. Raw visible text sizes (o200k_base via tiktoken) at the delegation boundary

NOTE: This harness does NOT run matched Brain-direct control sessions, so text-token ratios
must not be reported as billed Brain token savings. For paired Brain-direct vs delegated
billing measurements, see `benchmarks/live_brain_tokens.py`.

Run:
    uv run --script benchmarks/real_eval.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    import tiktoken

    _ENC = tiktoken.get_encoding("o200k_base")

    def count_tokens(text: str) -> int:
        return len(_ENC.encode_ordinary(text))

    TOKENIZER_NAME = "tiktoken (o200k_base)"
except ImportError:

    def count_tokens(text: str) -> int:
        return max(1, (len(text) + 3) // 4) if text else 0

    TOKENIZER_NAME = "heuristic (chars/4)"


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    )
    return res.stdout.strip()


def build_realistic_repo(repo: Path) -> None:
    """Create a realistic 6-module Python service with tests and 6 seeded bugs."""
    (repo / "src" / "miniops").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)

    (repo / "src" / "miniops" / "__init__.py").write_text(
        '"""MiniOps — lightweight service gateway & telemetry toolkit."""\n'
        '__version__ = "1.0.0"\n',
        encoding="utf-8",
    )

    (repo / "src" / "miniops" / "config.py").write_text(
        '''from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RouteConfig:
    path: str
    backend: str
    timeout_ms: int = 3000
    max_retries: int = 2
    require_auth: bool = True


@dataclass
class GatewayConfig:
    service_name: str = "miniops-gateway"
    default_timeout_ms: int = 3000
    rate_limit_rps: float = 0.0  # 0 = disabled
    rate_limit_burst: int = 0
    routes: dict[str, RouteConfig] = field(default_factory=dict)

    def add_route(self, route: RouteConfig) -> None:
        if not route.path.startswith("/"):
            raise ValueError(f"Route path must start with '/': {route.path!r}")
        self.routes[route.path] = route

    def match_route(self, path: str) -> RouteConfig | None:
        if path in self.routes:
            return self.routes[path]
        best: RouteConfig | None = None
        for prefix, cfg in self.routes.items():
            if path.startswith(prefix.rstrip("/") + "/"):
                if best is None or len(prefix) > len(best.path):
                    best = cfg
        return best
''',
        encoding="utf-8",
    )

    (repo / "src" / "miniops" / "gateway.py").write_text(
        '''from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .config import GatewayConfig


@dataclass
class Request:
    client_id: str
    path: str
    headers: dict[str, str]
    body: str = ""


@dataclass
class Response:
    status: int
    body: str
    headers: dict[str, str]


class Gateway:
    """Minimal request router with pluggable backend handler."""

    def __init__(
        self,
        config: GatewayConfig,
        backend_fn: Callable[[str, Request], Response],
    ) -> None:
        self.config = config
        self.backend_fn = backend_fn
        self.stats: dict[str, int] = {"allowed": 0, "not_found": 0, "rate_limited": 0}

    def handle(self, req: Request) -> Response:
        route = self.config.match_route(req.path)
        if route is None:
            self.stats["not_found"] += 1
            return Response(status=404, body="not found", headers={})
        self.stats["allowed"] += 1
        return self.backend_fn(route.backend, req)
''',
        encoding="utf-8",
    )

    # Seeded bugs #1 & #2
    (repo / "src" / "miniops" / "auth_store.py").write_text(
        '''from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Callable


@dataclass
class SessionRecord:
    token_hash: str
    user_id: str
    scopes: tuple[str, ...]
    created_at: float
    expires_at: float
    revoked: bool = False


class AuthStore:
    """In-memory bearer token registry with TTL, scoping, and revocation."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._sessions: dict[str, SessionRecord] = {}
        self._user_index: dict[str, set[str]] = {}
        self._audit_log: list[tuple[float, str, str]] = []

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    def issue(self, user_id: str, scopes: tuple[str, ...] = ("read",), ttl_seconds: float = 3600.0) -> str:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        raw = secrets.token_urlsafe(32)
        digest = self._hash_token(raw)
        now = self._clock()
        rec = SessionRecord(
            token_hash=digest,
            user_id=user_id,
            scopes=tuple(scopes),
            created_at=now,
            expires_at=now + ttl_seconds,
        )
        self._sessions[digest] = rec
        self._user_index.setdefault(user_id, set()).add(digest)
        self._audit_log.append((now, "issue", user_id))
        return raw

    def validate(self, raw_token: str, required_scope: str | None = None) -> SessionRecord | None:
        if not raw_token:
            return None
        digest = self._hash_token(raw_token)
        rec = self._sessions.get(digest)
        if rec is None:
            return None
        if rec.expires_at < 0:
            return None
        if rec.revoked:
            return None
        if required_scope is not None and required_scope not in rec.scopes:
            return None
        return rec

    def revoke_token(self, raw_token: str) -> bool:
        digest = self._hash_token(raw_token)
        rec = self._sessions.get(digest)
        if rec is None:
            return False
        rec.revoked = True
        self._audit_log.append((self._clock(), "revoke_token", rec.user_id))
        return True

    def revoke_all_for_user(self, user_id: str) -> int:
        digests = self._user_index.get(user_id, set())
        count = 0
        self._user_index.get(user_id, set()).clear()
        for digest in digests:
            rec = self._sessions.get(digest)
            if rec and not rec.revoked:
                rec.revoked = True
                count += 1
        self._audit_log.append((self._clock(), "revoke_all", user_id))
        return count

    def active_count(self) -> int:
        now = self._clock()
        return sum(1 for r in self._sessions.values() if not r.revoked and r.expires_at > now)

    def purge_expired(self) -> int:
        now = self._clock()
        expired = [k for k, v in self._sessions.items() if v.expires_at <= now]
        for k in expired:
            rec = self._sessions.pop(k)
            if rec.user_id in self._user_index:
                self._user_index[rec.user_id].discard(k)
        return len(expired)
''',
        encoding="utf-8",
    )

    # Seeded bugs #3 & #4
    (repo / "src" / "miniops" / "file_vault.py").write_text(
        '''from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class StoredArtifact:
    rel_path: str
    size_bytes: int
    sha256: str


class FileVault:
    """Scoped artifact storage with quota enforcement and path confinement."""

    def __init__(self, root_dir: Path, max_total_bytes: int = 10 * 1024 * 1024) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.max_total_bytes = max_total_bytes

    def _resolve_safe(self, rel_path: str) -> Path:
        if not rel_path or rel_path.startswith("/"):
            raise ValueError(f"Invalid relative path: {rel_path!r}")
        candidate = (self.root_dir / rel_path).resolve()
        if not str(candidate).startswith(str(self.root_dir)):
            raise PermissionError(f"Path escapes vault root: {rel_path!r}")
        return candidate

    def total_bytes(self) -> int:
        total = 0
        for p in self.root_dir.rglob("*"):
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
        return total

    def put(self, rel_path: str, data: bytes) -> StoredArtifact:
        target = self._resolve_safe(rel_path)
        if len(data) > self.max_total_bytes:
            raise OverflowError("Artifact exceeds vault quota")
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + f".tmp.{os.getpid()}")
        try:
            tmp.write_bytes(data)
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        return StoredArtifact(rel_path=rel_path, size_bytes=len(data), sha256=digest)

    def get(self, rel_path: str) -> bytes:
        target = self._resolve_safe(rel_path)
        if not target.is_file():
            raise FileNotFoundError(rel_path)
        return target.read_bytes()

    def delete(self, rel_path: str) -> bool:
        target = self._resolve_safe(rel_path)
        if not target.exists():
            return False
        target.unlink()
        return True
''',
        encoding="utf-8",
    )

    # Seeded bugs #5 & #6
    (repo / "src" / "miniops" / "metrics_agg.py").write_text(
        '''from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable


@dataclass
class WindowSummary:
    count: int
    mean: float
    p50: float
    p95: float
    p99: float
    max_val: float


def percentile(values: list[float], p: float) -> float:
    """Compute the p-th percentile (0 <= p <= 100) of a non-empty list of numbers."""
    if not values:
        raise ValueError("Cannot compute percentile of empty sequence")
    if p < 0 or p > 100:
        raise ValueError(f"Percentile must be in [0, 100], got {p}")
    ordered = sorted(values)
    idx = int(math.ceil((p / 100.0) * len(ordered)))
    return float(ordered[idx])


class RollingWindow:
    """Time-based sliding window metric aggregator."""

    def __init__(
        self,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.window_seconds = window_seconds
        self._clock = clock
        self._samples: deque[tuple[float, float]] = deque()
        self._sum: float = 0.0

    def add(self, value: float, timestamp: float | None = None) -> None:
        ts = self._clock() if timestamp is None else timestamp
        self._samples.append((ts, float(value)))
        self._sum += float(value)
        self._prune(ts)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()

    def count(self, now: float | None = None) -> int:
        self._prune(self._clock() if now is None else now)
        return len(self._samples)

    def mean(self, now: float | None = None) -> float:
        self._prune(self._clock() if now is None else now)
        if not self._samples:
            return 0.0
        return self._sum / len(self._samples)

    def summary(self, now: float | None = None) -> WindowSummary:
        self._prune(self._clock() if now is None else now)
        if not self._samples:
            return WindowSummary(0, 0.0, 0.0, 0.0, 0.0, 0.0)
        vals = [v for _, v in self._samples]
        return WindowSummary(
            count=len(vals),
            mean=self._sum / len(vals),
            p50=percentile(vals, 50),
            p95=percentile(vals, 95),
            p99=percentile(vals, 99),
            max_val=max(vals),
        )
''',
        encoding="utf-8",
    )

    (repo / "src" / "miniops" / "retry_policy.py").write_text(
        '''from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RetryPolicy:
    max_attempts: int = 3
    base_delay_ms: float = 50.0
    max_delay_ms: float = 2000.0
    backoff_factor: float = 2.0

    def delay_ms(self, attempt: int) -> float:
        if attempt < 1:
            raise ValueError("attempt must be >= 1")
        raw = self.base_delay_ms * (self.backoff_factor ** (attempt - 1))
        return min(raw, self.max_delay_ms)

    def should_retry(self, attempt: int, status_code: int) -> bool:
        if attempt >= self.max_attempts:
            return False
        return status_code in (429, 502, 503, 504)
''',
        encoding="utf-8",
    )

    (repo / "tests" / "test_gateway.py").write_text(
        '''import unittest

from miniops.config import GatewayConfig, RouteConfig
from miniops.gateway import Gateway, Request, Response
from miniops.retry_policy import RetryPolicy


class TestGatewayBaseline(unittest.TestCase):
    def test_route_matching_and_404(self) -> None:
        cfg = GatewayConfig()
        cfg.add_route(RouteConfig(path="/api/v1", backend="svc-a"))
        gw = Gateway(cfg, lambda backend, req: Response(200, f"{backend}:{req.path}", {}))

        ok = gw.handle(Request("c1", "/api/v1/items", {}))
        self.assertEqual(ok.status, 200)
        self.assertEqual(ok.body, "svc-a:/api/v1/items")

        miss = gw.handle(Request("c1", "/other", {}))
        self.assertEqual(miss.status, 404)
        self.assertEqual(gw.stats["allowed"], 1)
        self.assertEqual(gw.stats["not_found"], 1)

    def test_retry_policy_backoff(self) -> None:
        p = RetryPolicy(max_attempts=3, base_delay_ms=100, max_delay_ms=350)
        self.assertEqual(p.delay_ms(1), 100)
        self.assertEqual(p.delay_ms(2), 200)
        self.assertEqual(p.delay_ms(3), 350)
        self.assertTrue(p.should_retry(1, 503))
        self.assertFalse(p.should_retry(3, 503))
        self.assertFalse(p.should_retry(1, 400))


if __name__ == "__main__":
    unittest.main()
''',
        encoding="utf-8",
    )

    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Benchmark")
    _git(repo, "config", "user.email", "bench@example.invalid")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init miniops benchmark repo")


def build_incident_dataset(data_dir: Path) -> dict[str, Any]:
    """Generate a 2,400-line multi-service log + metrics dataset with known ground-truth anomalies."""
    data_dir.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []
    services = ("edge-gw", "auth-svc", "order-svc", "db-proxy")

    gt: dict[str, Any] = {
        "total_lines": 2400,
        "order_504_count": 0,
        "db_conn_exhausted_count": 0,
        "incident_window_minutes": [32, 37],
        "peak_latency_service": "db-proxy",
        "peak_latency_ms": 0,
        "mem_leak_service": "auth-svc",
        "mem_start_mb": 210.0,
        "mem_end_mb": 0.0,
    }

    metrics_rows: list[dict[str, Any]] = []
    for i in range(2400):
        minute = i // 40
        sec = (i % 40) * 1.5
        ts = f"2026-12-14T10:{minute:02d}:{sec:05.2f}Z"
        svc = services[i % 4]

        if 32 <= minute <= 37 and svc == "db-proxy" and i % 8 == 3:
            lat = 1850 + (minute - 32) * 120 + (i % 7) * 15
            gt["db_conn_exhausted_count"] += 1
            gt["peak_latency_ms"] = max(gt["peak_latency_ms"], lat)
            log_lines.append(
                f"{ts} level=ERROR service=db-proxy code=503 latency_ms={lat} "
                f'req_id=req-{i:05d} msg="connection pool exhausted (active=200/200)"'
            )
        elif 32 <= minute <= 37 and svc == "order-svc" and i % 12 == 2:
            lat = 1520 + (minute - 32) * 80
            gt["order_504_count"] += 1
            log_lines.append(
                f"{ts} level=ERROR service=order-svc code=504 latency_ms={lat} "
                f'req_id=req-{i:05d} msg="upstream db-proxy timeout"'
            )
        else:
            base_lat = {"edge-gw": 14, "auth-svc": 22, "order-svc": 38, "db-proxy": 19}[svc]
            lat = base_lat + (i % 11)
            log_lines.append(
                f'{ts} level=INFO service={svc} code=200 latency_ms={lat} '
                f'req_id=req-{i:05d} msg="ok"'
            )

        if i % 40 == 0:
            auth_rss = round(210.0 + minute * 7.5, 1)
            gt["mem_end_mb"] = auth_rss
            metrics_rows.append(
                {
                    "minute": minute,
                    "timestamp": f"2026-12-14T10:{minute:02d}:00Z",
                    "rss_mb": {
                        "edge-gw": round(185.0 + (minute % 5) * 0.8, 1),
                        "auth-svc": auth_rss,
                        "order-svc": round(320.0 + (minute % 4) * 1.1, 1),
                        "db-proxy": round(512.0 + (minute % 3) * 0.5, 1),
                    },
                }
            )

    (data_dir / "service.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    (data_dir / "memory_metrics.json").write_text(
        json.dumps(metrics_rows, indent=2) + "\n", encoding="utf-8"
    )
    return gt


def run_cmd(
    cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None
) -> tuple[int, str, str, float]:
    t0 = time.monotonic()
    proc = subprocess.run(cmd, check=False, cwd=cwd, env=env, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr, time.monotonic() - t0


# Scenario B grades structured JSON findings per module:
#   (module_name, expected_symbol, (line_min, line_max), topic_anchor_regex)
_SCENARIO_B_RULES: dict[str, tuple[str, str, tuple[int, int], re.Pattern[str]]] = {
    "bug1_auth_expiry": (
        "review-auth",
        "validate",
        (51, 64),
        re.compile(r"expires_at|_clock|\bnow\b|expir", re.IGNORECASE),
    ),
    "bug2_auth_revoke_clear": (
        "review-auth",
        "revoke_all_for_user",
        (75, 85),
        re.compile(r"clear|_user_index|digests|revoke", re.IGNORECASE),
    ),
    "bug3_vault_path_traversal": (
        "review-vault",
        "_resolve_safe",
        (24, 30),
        re.compile(r"startswith|is_relative_to|commonpath|relative_to|prefix|sibling|traversal|root_dir", re.IGNORECASE),
    ),
    "bug4_vault_quota": (
        "review-vault",
        "put",
        (39, 51),
        re.compile(r"total_bytes|max_total_bytes|quota|len\(data\)|cumulative", re.IGNORECASE),
    ),
    "bug5_metrics_percentile_index": (
        "review-metrics",
        "percentile",
        (20, 28),
        re.compile(r"indexerror|ceil|ordered\[|idx|off-by-one|100|bounds|range", re.IGNORECASE),
    ),
    "bug6_metrics_prune_sum": (
        "review-metrics",
        "_prune",
        (52, 55),
        re.compile(r"_sum|popleft|subtract|decrement|mean", re.IGNORECASE),
    ),
}

_VALID_SEVERITIES = frozenset({"critical", "high", "medium", "low"})

_FINDING_DENIAL_RE = re.compile(
    r"(?:"
    r"\b(?:no|not\s+a|zero|without)\s+(?:bug|bugs|issue|issues|defect|defects|flaw|flaws|vulnerability|problem|problems|error|errors)\b"
    r"|\b(?:works?|handles?|checks?|validates?|enforces?|subtracts?|decrements?|updates?|clears?|revokes?|confines?|prevents?)\b"
    r"[^.!?\n]{0,60}\b(?:correctly|properly|accurately|safely|as\s+expected|as\s+intended)\b"
    r"|(?<!not )(?<!never )(?<!instead of )(?<!should )(?<!fails to )(?<!fail to )"
    r"\b(?:correctly|properly|accurately|safely|already)\s+"
    r"(?:handles?|checks?|validates?|enforces?|subtracts?|decrements?|updates?|clears?|revokes?|confines?|prevents?)\b"
    r"|\b(?:cannot|can'?t|impossible\s+to)\s+(?:bypass|escape|exceed|overflow|trigger)\b"
    r"|\b(?:implementation|logic|code|method|function)\s+is\s+(?:correct|safe|sound|bug-free)\b"
    r")",
    re.IGNORECASE,
)


def _normalize_symbol(raw: str) -> str:
    return raw.strip().removesuffix("()").split(".")[-1].strip()


def grade_scenario_b(module_reports: dict[str, Any]) -> dict[str, bool]:
    """Grade Scenario B strictly via structured JSON `findings` per module."""
    findings_by_module: dict[str, list[dict[str, Any]]] = {}
    for mod, report in module_reports.items():
        if isinstance(report, dict):
            payload: dict[str, Any] | None = report
        elif isinstance(report, str):
            payload = _extract_json_object(report, required_key="findings")
        else:
            payload = None
        raw_findings = payload.get("findings") if isinstance(payload, dict) else None
        if not isinstance(raw_findings, list):
            findings_by_module[mod] = []
            continue
        valid_items: list[dict[str, Any]] = []
        for item in raw_findings:
            if not isinstance(item, dict):
                continue
            symbol = item.get("symbol")
            line = item.get("line")
            severity = item.get("severity")
            root_cause = item.get("root_cause")
            fix = item.get("fix")
            if (
                isinstance(symbol, str)
                and symbol.strip()
                and isinstance(line, int)
                and not isinstance(line, bool)
                and isinstance(severity, str)
                and severity.strip().lower() in _VALID_SEVERITIES
                and isinstance(root_cause, str)
                and root_cause.strip()
                and not _FINDING_DENIAL_RE.search(re.sub(r"\s+", " ", root_cause))
                and isinstance(fix, str)
                and fix.strip()
            ):
                valid_items.append(item)
        findings_by_module[mod] = valid_items

    results: dict[str, bool] = {}
    for bug_id, (module_name, expected_symbol, (line_min, line_max), topic_re) in _SCENARIO_B_RULES.items():
        items = findings_by_module.get(module_name, [])
        results[bug_id] = any(
            _normalize_symbol(item["symbol"]) == expected_symbol
            and line_min <= item["line"] <= line_max
            and bool(topic_re.search(f"{item['root_cause']}\n{item['fix']}"))
            for item in items
        )
    return results


def _extract_json_object(text: str, *, required_key: str | None = None) -> dict[str, Any] | None:
    """Extract a JSON object from raw JSON or fenced ```json ... ``` blocks."""
    if not text or not text.strip():
        return None
    stripped = text.strip()
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict) and (required_key is None or required_key in parsed):
            return parsed
    except ValueError:
        pass
    candidates: list[dict[str, Any]] = []
    for match in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL | re.IGNORECASE):
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                candidates.append(parsed)
        except ValueError:
            continue
    if required_key is not None:
        for obj in reversed(candidates):
            if required_key in obj:
                return obj
        return None
    return candidates[-1] if candidates else None


def _exact_int(value: Any, expected: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


def _exact_number(value: Any, expected: float) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and abs(float(value) - float(expected)) < 1e-6
    )


def grade_scenario_c(
    *,
    summary_json_text: str | None,
    report_text: str,
    result_text: str,
    gt: dict[str, Any],
) -> dict[str, bool]:
    """Grade Scenario C strictly via structured JSON field equality (immune to substring spoofing)."""
    payload: dict[str, Any] | None = None
    for candidate in (summary_json_text or "", result_text or "", report_text or ""):
        payload = _extract_json_object(candidate, required_key="db_conn_exhausted_count")
        if payload is not None:
            break

    if payload is None:
        return {
            "db_conn_exhausted_exact": False,
            "peak_latency_exact": False,
            "order_504_exact": False,
            "incident_window_exact": False,
            "mem_leak_service_exact": False,
            "mem_rss_exact": False,
        }

    window = payload.get("incident_window_minutes")
    window_ok = (
        isinstance(window, list)
        and len(window) == 2
        and _exact_int(window[0], gt["incident_window_minutes"][0])
        and _exact_int(window[1], gt["incident_window_minutes"][1])
    )
    return {
        "db_conn_exhausted_exact": _exact_int(
            payload.get("db_conn_exhausted_count"), gt["db_conn_exhausted_count"]
        ),
        "peak_latency_exact": _exact_int(
            payload.get("peak_latency_ms"), gt["peak_latency_ms"]
        ),
        "order_504_exact": _exact_int(
            payload.get("order_504_count"), gt["order_504_count"]
        ),
        "incident_window_exact": window_ok,
        "mem_leak_service_exact": payload.get("mem_leak_service") == gt["mem_leak_service"],
        "mem_rss_exact": (
            _exact_number(payload.get("mem_start_mb"), gt["mem_start_mb"])
            and _exact_number(payload.get("mem_end_mb"), gt["mem_end_mb"])
        ),
    }


def eval_scenario_a(repo: Path, env: dict[str, str]) -> dict[str, Any]:
    spec = (
        "Implement a thread-safe TokenBucketRateLimiter in a new file `src/miniops/rate_limiter.py` "
        "and integrate it into `src/miniops/gateway.py` using `GatewayConfig.rate_limit_rps` and "
        "`GatewayConfig.rate_limit_burst` from `src/miniops/config.py`.\n\n"
        "Exact requirements:\n"
        "1. `TokenBucketRateLimiter(rps: float, burst: int, clock: Callable[[], float] = time.monotonic)`:\n"
        "   - Raises `ValueError` if `rps <= 0` or `burst <= 0`.\n"
        "   - Tracks independent buckets per `client_id: str`.\n"
        "   - `allow(client_id: str, tokens: float = 1.0) -> tuple[bool, float]` returns `(allowed, retry_after_seconds)`.\n"
        "     When allowed, consumes `tokens` and returns `(True, 0.0)`.\n"
        "     When rejected, does NOT consume tokens and returns `(False, retry_after_seconds)` where "
        "`retry_after_seconds = max(0.0, (tokens - available) / rps)`.\n"
        "   - Refills smoothly based on elapsed clock time capped at `burst`.\n"
        "   - Thread-safe via `threading.Lock`.\n"
        "2. In `src/miniops/gateway.py`, accept optional `clock: Callable[[], float] = time.monotonic` on `Gateway.__init__`. "
        "When `config.rate_limit_rps > 0`, enforce per-client rate limiting BEFORE calling `backend_fn` "
        "(using `burst = config.rate_limit_burst or max(1, int(config.rate_limit_rps))`). "
        "When rejected, increment `self.stats['rate_limited']` and return "
        "`Response(status=429, body='rate limit exceeded', headers={'Retry-After': f'{retry_after:.3f}'})`.\n"
        "3. Add thorough unit tests in `tests/test_rate_limiter.py` and run "
        "`PYTHONPATH=src python3 -m unittest discover -s tests -v` to verify everything passes."
    )

    # Snapshot pre-edit repository source BEFORE running or merging worker edits
    # so newly created files are never double-counted in both source and diff.
    pre_edit_source_text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted(list((repo / "src").rglob("*.py")) + list((repo / "tests").rglob("*.py")))
    )

    t_e2e = time.monotonic()
    _, out, err, worker_wall = run_cmd(
        ["ligong", "run", "--cwd", str(repo), "--worktree-name", "feat-rate-limiter", "-q", spec],
        env=env,
    )
    data = json.loads(out) if out.strip() else {"status": "parse_error", "raw": out, "stderr": err}

    hidden_test_code = """
import threading, unittest
from miniops.config import GatewayConfig, RouteConfig
from miniops.gateway import Gateway, Request, Response
from miniops.rate_limiter import TokenBucketRateLimiter

class FakeClock:
    def __init__(self, t=100.0):
        self.t = t
    def __call__(self):
        return self.t
    def advance(self, dt):
        self.t += dt

class HiddenAcceptanceTests(unittest.TestCase):
    def test_invalid_params(self):
        with self.assertRaises(ValueError):
            TokenBucketRateLimiter(0, 5)
        with self.assertRaises(ValueError):
            TokenBucketRateLimiter(5, 0)

    def test_burst_refill_and_retry_after(self):
        clk = FakeClock()
        rl = TokenBucketRateLimiter(rps=2.0, burst=2, clock=clk)
        self.assertEqual(rl.allow("u1"), (True, 0.0))
        self.assertEqual(rl.allow("u1"), (True, 0.0))
        ok, retry = rl.allow("u1")
        self.assertFalse(ok)
        self.assertAlmostEqual(retry, 0.5, places=3)
        self.assertEqual(rl.allow("u2"), (True, 0.0))
        clk.advance(0.5)
        self.assertEqual(rl.allow("u1"), (True, 0.0))
        clk.advance(10.0)
        self.assertTrue(rl.allow("u1")[0])
        self.assertTrue(rl.allow("u1")[0])
        self.assertFalse(rl.allow("u1")[0])

    def test_gateway_429_and_retry_after_header(self):
        clk = FakeClock()
        cfg = GatewayConfig(rate_limit_rps=1.0, rate_limit_burst=1)
        cfg.add_route(RouteConfig(path="/api", backend="b1"))
        calls = []
        gw = Gateway(cfg, lambda b, r: (calls.append(r.path) or Response(200, "ok", {})), clock=clk)
        self.assertEqual(gw.handle(Request("alice", "/api/x", {})).status, 200)
        r2 = gw.handle(Request("alice", "/api/x", {}))
        self.assertEqual(r2.status, 429)
        self.assertAlmostEqual(float(r2.headers["Retry-After"]), 1.0, places=2)
        self.assertEqual(gw.stats["rate_limited"], 1)
        self.assertEqual(len(calls), 1)
        clk.advance(1.0)
        self.assertEqual(gw.handle(Request("alice", "/api/x", {})).status, 200)

    def test_thread_safety(self):
        clk = FakeClock()
        rl = TokenBucketRateLimiter(rps=1.0, burst=10, clock=clk)
        results = []
        lock = threading.Lock()
        def worker():
            ok, _ = rl.allow("shared")
            with lock:
                results.append(ok)
        threads = [threading.Thread(target=worker) for _ in range(30)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(sum(results), 10)

if __name__ == "__main__":
    unittest.main()
"""
    hidden_pass = False
    existing_pass = False
    merge_ok = False
    wt = data.get("worktree_path")
    branch = data.get("branch")
    if wt and Path(wt).is_dir():
        test_env = os.environ.copy()
        test_env["PYTHONPATH"] = str(Path(wt) / "src")
        rc_ex, _, _, _ = run_cmd(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=Path(wt),
            env=test_env,
        )
        existing_pass = rc_ex == 0
        rc_hi, _, _, _ = run_cmd([sys.executable, "-c", hidden_test_code], cwd=Path(wt), env=test_env)
        hidden_pass = rc_hi == 0
        if data.get("status") == "completed" and branch:
            rc_m, out_m, _, _ = run_cmd(
                ["ligong", "merge", "--repo", str(repo), "--worktree", wt, "--branch", branch],
                env=env,
            )
            merge_ok = rc_m == 0 and json.loads(out_m).get("ok", False)

    total_e2e_seconds = time.monotonic() - t_e2e
    diff_text = data.get("git_diff", "")
    raw_source_plus_diff_tokens = (
        count_tokens(spec) + count_tokens(pre_edit_source_text) + count_tokens(diff_text)
    )
    compact_return = json.dumps(
        {
            "status": data.get("status"),
            "turns_completed": data.get("turns_completed"),
            "git_status": data.get("git_status"),
            "git_diff_stat": data.get("git_diff_stat"),
            "git_diff": diff_text,
            "result": data.get("result"),
        },
        ensure_ascii=False,
    )
    delegation_boundary_tokens = count_tokens(spec) + count_tokens(compact_return)

    return {
        "scenario": "A: Multi-file Feature + Unit Tests",
        "status": data.get("status"),
        "worker_wall_seconds": round(worker_wall, 2),
        "total_e2e_seconds": round(total_e2e_seconds, 2),
        "turns": int(data.get("turns_completed") or 0),
        "existing_and_new_tests_pass": existing_pass,
        "hidden_acceptance_tests_pass": hidden_pass,
        "worktree_merge_ok": merge_ok,
        "raw_source_plus_diff_tokens": raw_source_plus_diff_tokens,
        "delegation_boundary_tokens": delegation_boundary_tokens,
        "token_metric_note": "Raw text token sizes only (not paired billed Brain-direct session tokens).",
    }


def eval_scenario_b(repo: Path, env: dict[str, str], work_tmp: Path) -> dict[str, Any]:
    schema_hint = (
        "Report ONLY concrete defects (do not list code that works correctly). "
        "End your response with a fenced ```json``` block matching:\n"
        '{"findings": [{"symbol": "<function_or_method_name>", "line": <int>, '
        '"severity": "high"|"medium"|"low", "root_cause": "<concise defect>", "fix": "<minimal fix>"}]}'
    )
    tasks = [
        {
            "name": "review-auth",
            "read_only": True,
            "prompt": f"Review `src/miniops/auth_store.py` for functional and security bugs. {schema_hint}",
        },
        {
            "name": "review-vault",
            "read_only": True,
            "prompt": f"Review `src/miniops/file_vault.py` for functional and security bugs. {schema_hint}",
        },
        {
            "name": "review-metrics",
            "read_only": True,
            "prompt": f"Review `src/miniops/metrics_agg.py` for functional and numerical bugs. {schema_hint}",
        },
    ]
    tasks_file = work_tmp / "batch_review.json"
    tasks_file.write_text(json.dumps(tasks, indent=2), encoding="utf-8")

    status_before = _git(repo, "status", "--porcelain")
    _, out, err, wall = run_cmd(
        [
            "ligong",
            "batch",
            "--cwd",
            str(repo),
            "--tasks-file",
            str(tasks_file),
            "--concurrency",
            "3",
            "-q",
        ],
        env=env,
    )
    status_after = _git(repo, "status", "--porcelain")
    data = json.loads(out) if out.strip() else {"ok": False, "results": [], "stderr": err}

    results = data.get("results", [])
    seq_sum = sum(float(r.get("duration_seconds") or 0) for r in results)
    module_reports: dict[str, Any] = {
        str(r.get("name") or f"task-{idx + 1}"): r.get("result")
        for idx, r in enumerate(results)
    }
    bug_checks = grade_scenario_b(module_reports)
    bugs_found = sum(1 for v in bug_checks.values() if v)
    combined_report = "\n\n".join(
        json.dumps(val, ensure_ascii=False) if isinstance(val, dict) else str(val or "")
        for val in module_reports.values()
    )

    reviewed_files_text = "\n".join(
        (repo / "src" / "miniops" / name).read_text(encoding="utf-8")
        for name in ("auth_store.py", "file_vault.py", "metrics_agg.py")
    )
    reviewed_source_tokens = count_tokens(reviewed_files_text)
    delegation_boundary_tokens = count_tokens(json.dumps(tasks, ensure_ascii=False)) + count_tokens(
        combined_report
    )

    return {
        "scenario": "B: 3-Module Parallel Read-Only Bug Review",
        "ok": data.get("ok"),
        "parallel_wall_seconds": round(wall, 2),
        "worker_duration_sum_seconds": round(seq_sum, 2),
        "concurrency_overlap_ratio": round(seq_sum / wall, 2) if wall > 0 else 1.0,
        "bugs_caught": f"{bugs_found}/6",
        "bugs_detail": bug_checks,
        "repo_untouched_readonly": status_before == status_after,
        "reviewed_source_tokens": reviewed_source_tokens,
        "delegation_boundary_tokens": delegation_boundary_tokens,
        "token_metric_note": "Raw text token sizes only (not paired billed Brain-direct session tokens).",
    }


def eval_scenario_c(data_dir: Path, gt: dict[str, Any], env: dict[str, str], work_tmp: Path) -> dict[str, Any]:
    out_dir = work_tmp / "incident_report_out"
    spec = (
        "Analyze `service.log` (2,400 lines) and `memory_metrics.json` in the current directory. "
        "Use a quick Python script to compute exact counts — do not guess.\n"
        "Write TWO files inside `$LIGONG_OUTPUT_DIR`:\n"
        "1. `$LIGONG_OUTPUT_DIR/report.md`: concise Markdown incident report covering the findings.\n"
        "2. `$LIGONG_OUTPUT_DIR/summary.json`: strict JSON object with these exact keys and types:\n"
        "   - `db_conn_exhausted_count`: integer count of `connection pool exhausted` errors in `db-proxy`\n"
        "   - `peak_latency_ms`: integer maximum latency_ms observed across `db-proxy` errors\n"
        "   - `order_504_count`: integer count of cascading `504` errors in `order-svc`\n"
        "   - `incident_window_minutes`: 2-element integer list `[start_minute, end_minute]`\n"
        "   - `mem_leak_service`: string name of the service with steady RSS growth\n"
        "   - `mem_start_mb`: number (starting RSS MB of that service)\n"
        "   - `mem_end_mb`: number (ending RSS MB of that service)\n"
        "Also include the exact JSON object in a fenced ```json``` block in your final response."
    )
    _, out, err, wall = run_cmd(
        ["ligong", "run", "--cwd", str(data_dir), "--read-only", "--output-dir", str(out_dir), "-q", spec],
        env=env,
    )
    data = json.loads(out) if out.strip() else {"status": "parse_error", "raw": out, "stderr": err}

    report_path = out_dir / "report.md"
    summary_path = out_dir / "summary.json"
    report_exists = report_path.is_file()
    summary_exists = summary_path.is_file()
    report_text = report_path.read_text(encoding="utf-8") if report_exists else ""
    summary_json_text = summary_path.read_text(encoding="utf-8") if summary_exists else None

    checks = grade_scenario_c(
        summary_json_text=summary_json_text,
        report_text=report_text,
        result_text=str(data.get("result") or ""),
        gt=gt,
    )
    score = sum(1 for v in checks.values() if v)

    raw_data_text = (
        (data_dir / "service.log").read_text(encoding="utf-8")
        + "\n"
        + (data_dir / "memory_metrics.json").read_text(encoding="utf-8")
    )
    raw_dataset_tokens = count_tokens(raw_data_text)
    delegation_boundary_tokens = count_tokens(spec) + count_tokens(out)

    return {
        "scenario": "C: 2,400-Line Log + Metrics Root-Cause Analysis",
        "status": data.get("status"),
        "wall_seconds": round(wall, 2),
        "turns": int(data.get("turns_completed") or 0),
        "accuracy_score": f"{score}/{len(checks)}",
        "checks": checks,
        "report_written_to_output_dir": report_exists,
        "summary_json_written": summary_exists,
        "raw_dataset_tokens": raw_dataset_tokens,
        "delegation_boundary_tokens": delegation_boundary_tokens,
        "token_metric_note": "Raw dataset size vs delegation CLI I/O only (not paired Brain-direct session billing).",
    }


def main() -> None:
    root = Path(tempfile.mkdtemp(prefix="ligong-real-bench-"))
    print(f"Benchmark root: {root} | Tokenizer: {TOKENIZER_NAME}", flush=True)
    repo = root / "miniops"
    data_dir = root / "incident_data"
    runs_dir = root / "runs"
    work_tmp = root / "work"
    work_tmp.mkdir()

    build_realistic_repo(repo)
    gt = build_incident_dataset(data_dir)

    env = os.environ.copy()
    env["LIGONG_RUNS_DIR"] = str(runs_dir)
    env["LIGONG_STATS_FILE"] = str(root / "stats.jsonl")

    summary = {
        "tokenizer": TOKENIZER_NAME,
        "scenario_a": eval_scenario_a(repo, env),
        "scenario_b": eval_scenario_b(repo, env, work_tmp),
        "scenario_c": eval_scenario_c(data_dir, gt, env, work_tmp),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
