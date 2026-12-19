from typing import Optional
"""Generates realistic mixed HTTP traffic (2xx, 404 warnings, slow requests, and 500 errors)
for TaskFlow API so Prometheus metrics, alerts, and Loki logs populate immediately.
Uses Python standard library only (no extra dependencies required).
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"


def send_request(method: str, path: str, payload: Optional[dict] = None) -> int:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code


def main() -> None:
    print(f"Sending mixed observability traffic to {BASE_URL} ...")
    counts: dict[int, int] = {}

    def track(code: int) -> None:
        counts[code] = counts.get(code, 0) + 1

    # 1. Normal health & root calls
    for _ in range(10):
        track(send_request("GET", "/"))
        track(send_request("GET", "/health"))
        track(send_request("GET", "/tasks"))
        time.sleep(0.15)

    # 2. Task creation (including a duplicate title to trigger WARNING log)
    created_ids = []
    titles = [
        "Set up Docker Compose",
        "Verify GitHub Actions CI/CD",
        "Inspect Grafana dashboard",
        "Verify GitHub Actions CI/CD",  # intentional duplicate -> WARNING
    ]
    for idx, title in enumerate(titles):
        req = urllib.request.Request(
            f"{BASE_URL}/tasks",
            data=json.dumps({"title": title, "priority": "high" if idx % 2 == 0 else "medium"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            track(resp.status)
            body = json.loads(resp.read().decode("utf-8"))
            created_ids.append(body["id"])

    # 3. Complete and delete one task
    if created_ids:
        track(send_request("PATCH", f"/tasks/{created_ids[0]}/complete"))
        track(send_request("DELETE", f"/tasks/{created_ids[-1]}"))

    # 4. Intentional 404 warnings
    for missing_id in (901, 902, 903, 904):
        track(send_request("GET", f"/tasks/{missing_id}"))
        time.sleep(0.1)

    # 5. Slow requests to show latency spikes on Grafana
    for delay in (0.35, 0.65, 0.90):
        track(send_request("GET", f"/simulate-slow?delay={delay}"))

    # 6. Intentional 500 errors to trigger ERROR logs & Prometheus alert rule
    for _ in range(8):
        track(send_request("GET", "/simulate-error"))
        time.sleep(0.25)

    print("Traffic generation complete! HTTP status summary:", counts)
    print("Open Grafana at http://localhost:3000 (Explore -> Loki or Dashboards -> ESOF401).")


if __name__ == "__main__":
    main()
