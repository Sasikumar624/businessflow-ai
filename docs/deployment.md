# Packaging and deployment evidence

D9.1 packaging is verified locally. Day 9 remains in progress. This image has not
been deployed or pushed; the earlier Day 6 hosted evidence does not verify this build.

## Image layout

`Dockerfile` has three stages. Node 24 builds the static Next.js export with `npm ci`
and an empty `NEXT_PUBLIC_API_BASE_URL`, so dashboard requests use the same origin.
The Python build stage downloads wheels for the resolved Linux runtime lock. The
final Python 3.12 image installs those wheels without network resolution, copies
application code/migrations and the export, and runs as UID 10001. Both base images
use digests observed from the successful build. There is no Node server at runtime.

The default command retains guarded Alembic startup, then `exec`s one Uvicorn worker
on `0.0.0.0` and `${PORT:-8000}`. Runtime defaults are production, replay and disabled
live inference. Database and origin configuration are supplied at runtime; no
production credentials were used in the packaging checks.

FastAPI mounts `/app/backend/static` after health, readiness, auth/run API and
OpenAPI routes. Unknown `/api/...` requests remain JSON 404 even if the export
contains an `api` directory. StaticFiles retains traversal protection. The existing
`/?run=<id>` dashboard URL reloads the same exported index. Backend-only local
development still works when the export directory is absent.

The build context excludes `.env*` at all levels, local credential directories,
Git, virtual environments, node_modules, caches, tests and generated host exports.
Only the Linux lock, runtime dependencies, application/migrations and built static
files are copied into the runtime. The final image contains no Node/npm, compiler,
Pytest, pip-tools or project `.env` files, as checked inside the running image.

## Runtime lock

`backend/requirements-linux.lock.txt` was resolved from `backend/pyproject.toml`
using pip-tools 7.7.0 inside Python 3.12 Linux, not a global-environment freeze.
Direct dependency versions were preserved. Regenerate from the repository root:

```powershell
docker run --rm --mount type=bind,source=E:/businessflow-ai/backend,target=/work --workdir /work python:3.12-slim sh -c "python -m pip install --no-cache-dir pip-tools==7.7.0 && python -m piptools compile --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file requirements-linux.lock.txt pyproject.toml"
docker build --tag businessflow-ai:day9 .
```

Review a regenerated lock and rerun tests before accepting changes. This is a Linux
runtime lock, including Linux-only packages; do not install it on Windows. Windows
and development lock/CI finalization are documented in [ci.md](ci.md). The temporary verification layer
installed Pytest 9.2.0 under runtime constraints; it is not the production image.
Sources checked: [pip-tools](https://pip-tools.pypa.io/en/stable/) and
[Next.js static export](https://nextjs.org/docs/app/guides/static-exports).

## Observed local checks — 2026-12-18

`docker build --tag businessflow-ai:day9 .` exited 0. Final local image manifest:
`sha256:871451a60dc3086fc78dc6bf234f643f8381ebd3d6bd6e78b283bdc0fd074503`.

A disposable PostgreSQL 17 container and network supplied synthetic storage.
The app's default command applied migrations to that database with explicit local
target selection. The existing checkpoint setup script initialized only that
disposable database. Readiness passed afterward; startup does not silently create
checkpoint tables during requests. The app ran with `PORT=8123`, 512 MiB memory
and 0.5 CPU caps, using the PostgreSQL container's network namespace.

The read-only runtime smoke script was run through stdin:

```powershell
Get-Content -Raw scripts/container_smoke.py | docker exec -i businessflow-d9-app python -
```

| Check | Observed result |
|---|---|
| `/health`, `/ready` | 200; healthy / ready |
| `/`, `/?run=synthetic-smoke` | 200; identical dashboard HTML |
| `/openapi.json` | 200; API schema |
| `/api/v1/auth/me` without a session | 401 |
| `/api/v1/unknown` | JSON 404 |
| Three exported CSS/JS assets | 200 |
| Runtime user | UID 10001 |
| Mode | replay, live disabled, no Groq key |
| Runtime tool exclusion / project env files | passed / zero |
| `python -m pip check` | no broken requirements |

Real MCP discovery in the production image returned exactly `create_customer`,
`upsert_crm`, and `draft_welcome_email`, with zero tool calls. The complete Linux
regression suite ran in a separate disposable verification layer with read-only
test/fixture mounts: **104 passed in 49.16 seconds**, one existing FastAPI telemetry
deprecation warning. Its sandbox effects used the existing synthetic approval
fixtures. Final customer, CRM and outbox counts in the disposable database were
all zero. No live inference occurred.

Local Ruff check and format check passed (83 files including the smoke script);
Linux-target mypy passed (52 source files). The two new static-routing tests also
passed on Windows. Frontend compilation/static export passed within the Linux
image build. Frontend source is unchanged from the verified Day 8 gates.

Idle memory samples were 116.2–116.3 MiB under the 512 MiB cap. These are not peak,
concurrent-load, 0.1-CPU or hosted measurements. No hosted capacity claim is made.
The smoke containers, their disposable database volume and network were removed;
local image tags/build cache remain.

Initial failures were resolved: the Docker daemon was stopped; an API/static test
exposed Windows separator handling; the first HTTP smoke found the static path
resolved one directory too high. The final smoke script also needed explicit byte
validation for typing and formatting. Failed attempts were not counted as passes.

D9.2 CI/development locks are locally verified in [ci.md](ci.md). D9.3 owns authorized hosting configuration,
and D9.4 owns remote/browser, cold-start and load checks. No billing was enabled.
