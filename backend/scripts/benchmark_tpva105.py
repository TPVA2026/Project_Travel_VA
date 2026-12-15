"""Live before/after benchmark for TPVA-105."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import httpx


CASES = [
    ("TC01", "H", 1, "Relaxed"),
    ("TC02", "H", 2, "Balanced"),
    ("TC03", "H", 3, "Packed"),
    ("TC04", "VN_48", 1, "Balanced"),
    ("TC05", "VN_48", 2, "Packed"),
    ("TC06", "VN_48", 3, "Relaxed"),
    ("TC07", "VN_68", 1, "Packed"),
    ("TC08", "VN_68", 2, "Relaxed"),
    ("TC09", "VN_68", 3, "Balanced"),
    ("TC10", "HCM", 1, "Relaxed"),
    ("TC11", "HCM", 2, "Balanced"),
    ("TC12", "HCM", 3, "Packed"),
]


def make_request(destination, days, pace):
    return {
        "travelPeriod": {
            "startDate": "2026-12-25"
        },
        "durationDays": days,
        "departureLocation": "Ho Chi Minh City",
        "travelers": {"count": 2},
        "budget": {
            "amount": 8000000,
            "currency": "VND",
            "scope": "group"
        },
        "preferences": {
            "destination": destination
        },
        "additionalRequirements": f"Trip pace: {pace}"
    }


def run_case(client, base_url, case):
    test, destination, days, pace = case
    request = make_request(destination, days, pace)

    record = {
        "test": test,
        "destination": destination,
        "days": days,
        "pace": pace,
        "request": request,
        "requestedCandidates": 3,
        "candidates": 0,
        "firstCandidateSeconds": None,
        "pipelineStatus": "FAILED",
        "error": None,
        "warnings": [],
        "candidateStatuses": [],
        "events": []
    }

    started = time.perf_counter()

    try:
        with client.stream(
            "POST",
            base_url + "/itineraries/pipeline-stream",
            json={"request": request, "count": 3}
        ) as response:

            record["httpStatus"] = response.status_code

            if response.status_code != 200:
                response.read()

                try:
                    body = response.json()
                    record["error"] = body.get(
                        "error", "HTTP_ERROR"
                    )
                    record["details"] = body
                except ValueError:
                    record["error"] = "HTTP_ERROR"

            else:
                for line in response.iter_lines():
                    if not line.strip():
                        continue

                    event = json.loads(line)
                    record["events"].append(event)

                    kind = event.get("type")

                    if kind == "candidate":
                        record["candidates"] += 1

                        if record["firstCandidateSeconds"] is None:
                            record["firstCandidateSeconds"] = round(
                                time.perf_counter() - started, 2
                            )

                        candidate = event.get("candidate", {})
                        record["candidateStatuses"].append(
                            candidate.get("status")
                        )

                    elif kind == "error":
                        record["error"] = event.get(
                            "code", "UNKNOWN"
                        )
                        record["details"] = event.get("details")

                    elif kind == "complete":
                        result = event.get("result", {})

                        record["pipelineStatus"] = result.get(
                            "pipelineStatus", "UNKNOWN"
                        )
                        record["warnings"] = result.get(
                            "warnings", []
                        )

                if record["pipelineStatus"] == "FAILED":
                    if not record["error"]:
                        record["error"] = "INCOMPLETE_STREAM"

    except httpx.TimeoutException:
        record["error"] = "BENCHMARK_TIMEOUT"

    except httpx.HTTPError:
        record["error"] = "BENCHMARK_NETWORK"

    except ValueError:
        record["error"] = "INVALID_STREAM_JSON"

    record["totalSeconds"] = round(
        time.perf_counter() - started, 2
    )

    return record


def summarize(records):
    total = len(records)

    statuses = Counter(
        r["pipelineStatus"] for r in records
    )

    errors = Counter(
        r["error"] for r in records if r["error"]
    )

    warnings = Counter(
        w.get("code", "UNKNOWN")
        for r in records
        for w in r["warnings"]
        if isinstance(w, dict)
    )

    first_times = [
        r["firstCandidateSeconds"]
        for r in records
        if r["firstCandidateSeconds"] is not None
    ]

    return {
        "totalRequests": total,
        "pipelineStatuses": dict(statuses),
        "errors": dict(errors),
        "warnings": dict(warnings),
        "totalCandidates": sum(
            r["candidates"] for r in records
        ),
        "candidateStatuses": dict(Counter(
            status
            for r in records
            for status in r["candidateStatuses"]
        )),
        "completeRate": round(
            100 * statuses["COMPLETE"] / total, 2
        ),
        "requestedCandidates": sum(
            r["requestedCandidates"] for r in records
        ),
        "candidateFulfillmentRate": round(
            100 * sum(r["candidates"] for r in records)
            / sum(r["requestedCandidates"] for r in records),
            2
        ),
        "candidateDeliveryRate": round(
            100 * sum(
                r["candidates"] > 0 for r in records
            ) / total, 2
        ),
        "averageSeconds": round(
            sum(r["totalSeconds"] for r in records) / total,
            2
        ),
        "averageFirstCandidateSeconds": (
            round(sum(first_times) / len(first_times), 2)
            if first_times else None
        )
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--phase",
        choices=["before", "after"],
        required=True
    )
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000"
    )
    parser.add_argument(
        "--resume", action="store_true"
    )
    args = parser.parse_args()

    if not 1 <= args.limit <= len(CASES):
        parser.error("--limit must be between 1 and 12")

    suffix = "_pilot" if args.limit < 12 else ""
    output = Path(
        f"live_tpva105_{args.phase}{suffix}.json"
    )

    records = []

    if output.exists():
        if not args.resume:
            parser.error(
                f"{output} already exists. Use --resume."
            )

        saved = json.loads(
            output.read_text(encoding="utf-8")
        )

        if saved.get("phase") != args.phase:
            parser.error("Saved benchmark phase mismatch")

        records = saved["results"]

        if len(records) > args.limit:
            parser.error("Saved benchmark exceeds limit")

        for record, case in zip(records, CASES):
            test, destination, days, pace = case

            if (
                record["test"] != test
                or record["request"] != make_request(
                    destination, days, pace
                )
                or record["requestedCandidates"] != 3
            ):
                parser.error("Saved benchmark case mismatch")

        print("Resuming with", len(records), "saved cases")

    with httpx.Client(timeout=600) as client:
        for case in CASES[len(records):args.limit]:
            print(f"\nRunning {case}...", flush=True)

            record = run_case(
                client, args.base_url, case
            )
            records.append(record)

            print(
                record["test"],
                record["pipelineStatus"],
                "Candidates:", record["candidates"],
                "Error:", record["error"],
                "Seconds:", record["totalSeconds"],
                flush=True
            )

            temporary = output.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({
                    "phase": args.phase,
                    "summary": summarize(records),
                    "results": records
                }, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )

            temporary.replace(output)

            if record["error"] in {
                "CONFIG", "VALIDATION_ERROR",
                "INVALID_REQUEST", "BENCHMARK_NETWORK"
            }:
                print("Stopping: check configuration/request.")
                break

            time.sleep(2)

    print("\nSUMMARY")
    print(json.dumps(summarize(records), indent=2))
    print("\nSaved:", output)


if __name__ == "__main__":
    main()
