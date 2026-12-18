"""Opt-in developer evaluation: fixed corpus, bounded calls, no business mutations."""

import argparse
import asyncio
import hashlib
import json
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from groq import AsyncGroq
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.db.models import LlmUsage, User, UserSession
from app.evals.scoring import assess_scenario, load_corpus, score_plan
from app.llm.errors import PlannerError
from app.llm.groq import MODEL_ID, GroqPlanner
from app.llm.replay import ReplayPlanner
from app.services.llm_quota import reserve_live_attempt

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "fixtures/evaluation/scenarios-v1.json"


async def evaluate(*, live: bool, output: Path, target: str = "local") -> None:
    """Persist each observation immediately; never overwrite a prior artifact."""
    corpus = load_corpus(CORPUS)
    settings = Settings()
    engine = None
    client = None
    sessions = None
    live_attempts = 0
    if live:
        settings.database_target = "local"
        url = settings.isolated_test_url() if target == "test" else settings.migration_url()
        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY is required for opt-in live evaluation")
        engine = create_async_engine(url, pool_size=1, max_overflow=0)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        client = AsyncGroq(
            api_key=settings.groq_api_key.get_secret_value(), timeout=30, max_retries=0
        )
    try:
        with output.open("x", encoding="utf-8", newline="\n") as artifact:
            digest = CORPUS.with_suffix(".sha256").read_text().strip()
            for prompt in ("planner_v1", "planner_v2") if live else ("recorded-fixture",):
                session_id = uuid4()
                if sessions:
                    async with sessions() as db:
                        user = await db.scalar(
                            select(User)
                            .where(User.role == "operator", User.is_active.is_(True))
                            .order_by(User.id)
                            .limit(1)
                        )
                        if user is None:
                            if target != "test":
                                raise ValueError("A provisioned active local operator is required")
                            user = User(
                                username=f"eval-{uuid4().hex}",
                                role="operator",
                                password_hash=PasswordHash.recommended().hash(
                                    secrets.token_urlsafe(32)
                                ),
                            )
                            db.add(user)
                            await db.flush()
                        db.add(
                            UserSession(
                                id=session_id,
                                user_id=user.id,
                                role="operator",
                                mode="live",
                                scope_id=uuid4(),
                                token_hash=hashlib.sha256(secrets.token_bytes(32)).digest(),
                                expires_at=datetime.now(UTC) + timedelta(hours=1),
                            )
                        )
                        await db.commit()
                for case in corpus.cases:
                    if case.kind != "planner":
                        continue
                    actual, request = await assess_scenario(case)
                    row: dict[str, object] = {
                        "fixture_id": case.id,
                        "corpus_sha256": digest,
                        "mode": "live" if live else "replay",
                        "prompt_version": prompt,
                        "model": MODEL_ID if live else "recorded-fixture",
                        "expected_outcome": case.expected,
                        "actual_outcome": actual,
                        "attempts": 0,
                        "latency_ms": None,
                        "input_tokens": None,
                        "output_tokens": None,
                        "schema_valid_first_pass": None,
                        "semantic_correct": actual == case.expected,
                        "error_code": None,
                    }
                    if request is not None:
                        started = time.perf_counter()
                        try:
                            if sessions and client:
                                if live_attempts >= 8:
                                    raise ValueError(
                                        "The evaluation's eight-call budget is exhausted"
                                    )
                                async with sessions() as db:
                                    await reserve_live_attempt(db, session_id=session_id)
                                live_attempts += 1
                                row["attempts"] = 1
                                result = await GroqPlanner(client, prompt_version=prompt).plan(
                                    request
                                )
                            else:
                                # Exact matching is preserved; unsupported input is an observed error.
                                result = ReplayPlanner().plan(request, fixture_id="acme_onboarding")
                            score = score_plan(request, result.plan.model_dump())
                            row.update(
                                actual_outcome=score.outcome,
                                schema_valid_first_pass=score.schema_valid,
                                semantic_correct=score.semantic_correct,
                                latency_ms=result.latency_ms,
                                input_tokens=result.input_tokens,
                                output_tokens=result.output_tokens,
                            )
                        except PlannerError as error:
                            row.update(
                                actual_outcome="FAILED",
                                semantic_correct=False,
                                error_code=error.code,
                            )
                            if error.code == "planner_invalid_output":
                                row["schema_valid_first_pass"] = False
                        row["wall_time_ms"] = int((time.perf_counter() - started) * 1000)
                        if sessions and row["attempts"] == 1:
                            async with sessions() as db:
                                db.add(
                                    LlmUsage(
                                        session_id=session_id,
                                        mode="live",
                                        model=MODEL_ID,
                                        prompt_version=prompt,
                                        latency_ms=row["wall_time_ms"],
                                        status="FAILED" if row["error_code"] else "SUCCEEDED",
                                        input_tokens=row["input_tokens"],
                                        output_tokens=row["output_tokens"],
                                        error_code=row["error_code"],
                                    )
                                )
                                await db.commit()
                    artifact.write(json.dumps(row, sort_keys=True) + "\n")
                    artifact.flush()
                    if live and row["attempts"] == 1:
                        await asyncio.sleep(22)  # At most three 2,048-token reservations/minute.
                if sessions:
                    async with sessions() as db:
                        session = await db.get(UserSession, session_id)
                        if session:
                            session.revoked_at = datetime.now(UTC)
                            await db.commit()
    finally:
        if client:
            await client.close()
        if engine:
            await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-free", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target", choices=("local", "test"), default="local")
    args = parser.parse_args()
    if args.live and not args.confirm_free:
        parser.error("Live evaluation requires current free-plan confirmation")
    if sys.platform == "win32":
        asyncio.run(
            evaluate(live=args.live, output=args.output, target=args.target),
            loop_factory=asyncio.SelectorEventLoop,
        )
    else:
        asyncio.run(evaluate(live=args.live, output=args.output, target=args.target))


if __name__ == "__main__":
    main()
