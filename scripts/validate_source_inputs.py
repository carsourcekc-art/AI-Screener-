"""Validate collection inputs without collecting data or calling any API."""
import json
import os
import re


def validate_inputs(target, request_id, gemini_budget):
    if target not in {"25", "50", "100", "200", "500"}:
        raise ValueError("Ticker count must be exactly 25, 50, 100, 200 or 500")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", request_id):
        raise ValueError("Provide a unique request ID using letters, numbers, dots, underscores or hyphens")
    if not re.fullmatch(r"[0-9]+", gemini_budget) or not 1 <= int(gemini_budget) <= 32:
        raise ValueError("Gemini attempt budget must be between 1 and 32")
    return {"target": int(target), "request_id": request_id,
            "gemini_request_budget": int(gemini_budget)}


if __name__ == "__main__":
    print(json.dumps(validate_inputs(os.environ.get("SCREENER_TARGET", ""),
                                    os.environ.get("SCREENER_REQUEST_ID", ""),
                                    os.environ.get("SCREENER_GEMINI_REQUEST_BUDGET", ""))))
