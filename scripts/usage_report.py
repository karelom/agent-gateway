import json
import sys
from collections import Counter
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "usage.jsonl"


def load_entries() -> list[dict]:
    if not LOG_FILE.exists():
        print(f"找不到用量紀錄檔: {LOG_FILE}")
        sys.exit(1)
    with open(LOG_FILE, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main() -> None:
    entries = load_entries()
    total = len(entries)
    if total == 0:
        print("用量紀錄檔目前是空的。")
        return

    status_counts = Counter(e.get("status", "unknown") for e in entries)
    route_counts = Counter(e.get("route") or "unknown" for e in entries)
    dispatcher_counts = Counter(e.get("dispatcher") or "ERROR" for e in entries)
    fallback_count = sum(1 for e in entries if e.get("fallback"))
    local_routed = sum(1 for e in entries if e.get("route") == "LOCAL")
    latencies = [e["latency_ms"] for e in entries if "latency_ms" in e]
    verify_errors = Counter(e["verify_error"] for e in entries if e.get("verify_error"))
    request_errors = Counter(e["error"] for e in entries if e.get("error"))

    print(f"總請求數: {total}\n")

    print("狀態分布:")
    for k, v in status_counts.items():
        print(f"  {k}: {v} ({v / total:.0%})")

    print("\n路由分布 (初步判斷):")
    for k, v in route_counts.items():
        print(f"  {k}: {v} ({v / total:.0%})")

    print("\n最終服務來源 (dispatcher):")
    for k, v in dispatcher_counts.items():
        print(f"  {k}: {v} ({v / total:.0%})")

    if local_routed:
        print(
            f"\nLOCAL fallback 到 CLOUD 的比例: "
            f"{fallback_count}/{local_routed} ({fallback_count / local_routed:.0%})"
        )

    if latencies:
        print(f"\n平均延遲: {sum(latencies) / len(latencies):.0f} ms")

    if verify_errors:
        print("\n常見驗證失敗原因 (前 5):")
        for msg, cnt in verify_errors.most_common(5):
            first_line = msg.splitlines()[0][:80]
            print(f"  {cnt}x  {first_line}")

    if request_errors:
        print("\n常見請求錯誤 (前 5):")
        for msg, cnt in request_errors.most_common(5):
            first_line = msg.splitlines()[0][:80]
            print(f"  {cnt}x  {first_line}")


if __name__ == "__main__":
    main()
