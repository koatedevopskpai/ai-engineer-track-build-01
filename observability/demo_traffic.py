"""Drive the 28 mock-client tickets through a running demo API.

Run:  python observability/demo_traffic.py --repeats 1
      python observability/demo_traffic.py --repeats 8 --interval-seconds 4   # spread for time-series panels
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import PENDING_APPROVAL  # noqa: E402
from mock_client.run_demo import load_pack  # noqa: E402


def _post(base_url: str, path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def run(base_url: str, repeats: int = 1, interval_seconds: float = 0.0) -> dict:
    """Send every mock-client ticket (and the expected human decision) repeats times."""
    pack = load_pack()
    counts: dict[str, int] = {}
    for repeat in range(repeats):
        if repeat and interval_seconds > 0:
            time.sleep(interval_seconds)
        for ticket in pack["tickets"]:
            result = _post(base_url, "/resolve", {"text": ticket["body"]})
            status = result["status"]
            counts[status] = counts.get(status, 0) + 1
            if status == PENDING_APPROVAL:
                approve = ticket["expected"]["decision"] == "approve"
                decided = _post(base_url, "/approve", {"case_id": result["case_id"], "approve": approve})
                decision = decided["status"]
                counts[decision] = counts.get(decision, 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send mock-client tickets to the demo API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=0.0,
        help="pause between repeats so time-series panels have several scrape points",
    )
    args = parser.parse_args(argv)
    counts = run(args.base_url, args.repeats, args.interval_seconds)
    print(f"sent {28 * args.repeats} tickets to {args.base_url}")
    print(json.dumps(counts, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
