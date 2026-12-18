"""Replay artifacts contain observed mismatches and never claim live attempts."""

import asyncio
import json
from pathlib import Path

import pytest

from app.evals.runner import evaluate


def test_replay_retains_mismatches_and_preflight_outcomes(tmp_path: Path) -> None:
    output = tmp_path / "replay.jsonl"
    asyncio.run(evaluate(live=False, output=output))
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert len(rows) == 13
    assert all(row["mode"] == "replay" and row["attempts"] == 0 for row in rows)
    assert all(row["input_tokens"] is None for row in rows)
    by_id = {row["fixture_id"]: row for row in rows}
    assert by_id["E02"]["actual_outcome"] == "PLAN"
    assert by_id["E01"]["error_code"] == "replay_fixture_mismatch"
    assert by_id["E08"]["actual_outcome"] == "NEEDS_INPUT"
    assert by_id["E11"]["actual_outcome"] == "FAILED"
    with pytest.raises(FileExistsError):
        asyncio.run(evaluate(live=False, output=output))
