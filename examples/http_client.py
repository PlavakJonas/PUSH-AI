from __future__ import annotations

import json
import urllib.request


def main() -> None:
    payload = json.dumps(
        {
            "numbers": [32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36],
            "minimum_confidence": 0.55,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        "http://127.0.0.1:8765/v1/analyze",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=5) as response:
        body = response.read().decode("utf-8")
        print(body)


if __name__ == "__main__":
    main()

