#!/usr/bin/env bash

set -euo pipefail

report_file=$(mktemp)
trap 'rm -f "$report_file"' EXIT
uv run python -m pytest -q --junitxml="$report_file"
uv run python - "$report_file" <<'PY'
import sys
import xml.etree.ElementTree as ET

suites = ET.parse(sys.argv[1]).getroot().iter("testsuite")
total = passed = 0
for suite in suites:
    count = int(suite.get("tests", 0))
    total += count
    passed += count - sum(int(suite.get(k, 0)) for k in ("failures", "errors", "skipped"))
print(f"TESTS: {passed}/{total}")
PY
