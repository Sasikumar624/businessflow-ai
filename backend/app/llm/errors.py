"""Safe planner errors suitable for controlled service/API mapping."""


class PlannerError(Exception):
    """Base error carrying only a stable non-sensitive category."""

    code = "planner_failed"


class PlannerUnavailableError(PlannerError):
    code = "planner_unavailable"


class PlannerOutputError(PlannerError):
    code = "planner_invalid_output"


class PlannerSemanticError(PlannerError):
    code = "planner_semantic_invalid"


class PlannerQuotaExceededError(PlannerError):
    code = "planner_quota_exceeded"


class PlannerBusyError(PlannerError):
    code = "planner_busy"


class PlannerDisabledError(PlannerError):
    code = "planner_live_disabled"


class ReplayFixtureError(PlannerError):
    code = "replay_fixture_invalid"


class ReplayFixtureNotFoundError(ReplayFixtureError):
    code = "replay_fixture_not_found"


class ReplayFixtureMismatchError(ReplayFixtureError):
    code = "replay_fixture_mismatch"
