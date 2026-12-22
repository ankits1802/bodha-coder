# 0146 A release needs every CI job passed on its commit, fails when ECS rolls a service back, and carries the whole task definition

Date: 2026-12-17

## Context

Production is released by `deploy.yml` in `CHARTMATE-APP/bodha-coder` on every push to its `main`, while CI runs
in `ankits1802/bodha-coder` ([0025](0025-staging-on-aws.md)). The 17 December infrastructure review found:

- Nothing linked the two. A push to the private `main` built, migrated and rolled out whatever CI had said about
  the commit, and a run by hand released any branch. CI cancelled the older run on `main` when a newer push came,
  so some commits on `main` never had a complete run.
- `release.sh` waited with `aws ecs wait services-stable`, whose success is "one deployment, as many tasks running
  as wanted" for every service. A service the deployment circuit breaker has put back on its previous revision
  meets that, so the release printed `Released` while that service ran the release before.
- New revisions were built from nine named fields. Nothing OpenTofu sets today was lost, but a task-level field it
  sets later (a volume, ephemeral storage, a PID mode) would be dropped at the next release, and a container
  mounting a dropped volume would not register.
- The migrate task was awaited with `aws ecs wait tasks-stopped`, which gives up after 100 reads six seconds apart
  (ten minutes) with a waiter error while the task keeps running. Index builds on the notes table can take longer.
- Every action ran on a tag that can be moved, including in the deploy job that holds the role, and `checkout`,
  `setup-python` and `setup-node` were on two majors each.
- `ci.yml` named no permissions, every checkout kept the token in `.git/config` while dependencies' code ran,
  and most jobs had no time limit (six hours by default).

The deploy role's session lasts one hour (`max_session_duration`), taken before the image builds.

This record amends [0025](0025-staging-on-aws.md), whose releases now also wait for the public repository's CI and
check the rollout, and [0050](0050-browser-journeys-and-production-canary.md), whose canary now runs by hand only
from `main`.

## Decision

- **CI gate.** After the checkout and before any AWS credentials, the deploy runs `release.sh gate`: it reads
  `GET /repos/ankits1802/bodha-coder/commits/<commit>/check-runs?filter=all` with the workflow's own token
  (`gh api --paginate --slurp`) and `release.py ci-gate` decides. It keeps the runs for exactly that commit made
  by the GitHub Actions app, takes for each job of the commit's own `ci.yml` the run with the highest id (the
  latest attempt, so a successful re-run of a failed job counts and a failure after a success stops it), and
  requires `completed` with `success`. A job with no run, or one queued, in progress, cancelled, skipped, timed
  out or neutral, stops the release and the message names it; so does GitHub not answering. The jobs carry no
  `name` and no matrix, so a check run's name is the job id. The gate never waits: a CI run still going on the
  commit stops the release, to be re-run once that run is green.
- **Main only.** The deploy and canary jobs, the two in the `production` environment, run only when the ref is
  `refs/heads/main`. That stops a run by hand from another branch at once; the controls that hold against a
  changed workflow are the environment's branch policy, set on GitHub, and the deploy role's trust, set in
  OpenTofu. The canary keeps the `production` environment, where its secrets are.
- **CI runs on main complete.** Runs are grouped by `github.ref` for pull requests and by commit for pushes, so a
  pull request still cancels its superseded run and every commit pushed to `main` keeps its own run.
- **Whole task definitions.** `release.py task-definition` copies the live definition and leaves out the fields
  ECS returns but `RegisterTaskDefinition` does not take, read from botocore 1.44.13's ECS model:
  `compatibilities`, `deleteRequestedAt`, `deregisteredAt`, `registeredAt`, `registeredBy`, `requiresAttributes`,
  `revision`, `status`, `taskDefinitionArn`. The review listed eight; `deleteRequestedAt` is the ninth. It sets
  the image and `APP_VERSION` (moved to the end of the list, as before) on the container named after the family
  and leaves any other container alone; a family without that container stops the release. Tags are not copied,
  as before: `describe-task-definition` returns them only with `--include TAGS`, which the role is not granted.
- **Rollout checked from what ECS reports.** After the updates `release.sh` reads the four services every 15
  seconds, the first read 15 seconds after the last update, for up to 15 minutes, and `release.py rollout`
  judges each against the revision it registered. Failed: the service is not `ACTIVE`, its primary deployment
  runs another revision (a rollback started or finished), or the new deployment's rollout is `FAILED`. Released:
  the new revision is the only deployment, with as many tasks running as wanted, and its rollout `COMPLETED`; at
  0 tasks wanted (the reader at rest, the worker and reader in a release that stops reading) the only deployment
  is enough, since ECS has no task to complete a rollout with. Anything else is waited for. A failed update names
  the services already moved. Then `SITE_URL` + `/api/health/ready` must answer `200` within about three minutes
  before `Released`.
- **Migrate task watched.** The task is read every 15 seconds until `STOPPED`, for up to 30 minutes. It succeeds
  only when every container exited `0`; otherwise the message names the task, the exit codes or that there was
  none, and the stop code and reasons ECS gave. A run that started no task names ECS's failures.
- **Time limits.** The release step assumes the role again (`unset-current-credentials`) just before it starts,
  so its waits, at most 30 + 15 minutes plus registration and the readiness check, end inside one one-hour
  session. The deploy job may take 90 minutes, room for cold image builds before the release. A test holds both
  sums against `release.sh` and the role's `max_session_duration`.
- **Checked offline.** `release.sh plan <folder>` writes each live task definition and the one the release
  would register, registering nothing, and `release.py rollout <file>` judges a saved `describe-services`, so
  both run against production read-only before a release. The decisions are tested on CI from hand-written
  fixtures with a placeholder account.
- **CI hardening.** Every workflow names its token's permissions (`ci.yml`: `contents: read`), every checkout
  sets `persist-credentials: false`, and every job has a time limit set well above its measured runs on 16 and
  17 December:

| Job | Measured | Limit |
|---|---|---|
| `hygiene` | under a minute | 10 |
| `backend` | 35 to 40 minutes | 90 |
| `frontend` | 4 to 5 minutes | 30 |
| `e2e` | 14 to 20 minutes | 45 (was 30) |
| `load` | 14 minutes | 180 (unchanged) |
| `images` | 2 minutes | 30 |
| `infra` | under a minute | 15 |
| CodeQL `analyze` | not measured | 60 |
| `deploy` | not measured | 90 (was 45) |
| `canary` | not measured | 15 (unchanged) |

- **Actions at fixed commits.** Each action runs at the commit of its latest release, the one its major tag
  pointed to on 17 December; for an annotated tag the commit it points to, not the tag object. A test refuses a
  tag or two commits of one action. To move one, change its commit in every workflow.

| Action | Release | Commit |
|---|---|---|
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | v7.1.0 | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/setup-node` | v7.2.0 | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `github/codeql-action` (`init`, `analyze`) | v4.39.7 | `536ab0cf61cdc964bbc218ac93b5274e7c297b2c` |
| `opentofu/setup-opentofu` | v2.0.2 | `a1320f892987e89d278cc92dc5adc984fb93aca4` |
| `aws-actions/configure-aws-credentials` | v6.3.3 | `789683517d297d8e6dae7a179e3ab5483a61a739` |
| `aws-actions/amazon-ecr-login` | v2.2.1 | `4e2d8e39d7a39068ab482ed3757ebcfbe06f5e47` |
| `docker/setup-buildx-action` | v4.4.1 | `f87e5991a6d7451dcb8d9637bfbc97413f497069` |
| `docker/build-push-action` | v7.4.0 | `c3c9e263c25d99ce0380d002d59b67737d91b0dc` |

- **Images.** CI's Postgres service containers and both Dockerfiles' base images come from the ECR Public copy of
  the official images (`public.ecr.aws/docker/library`, same digests as Docker Hub), so Docker Hub's pull limits
  no longer stop CI. The `images` job runs k6 from `ghcr.io/grafana/k6:2.4.0`, the same digest as Docker Hub's
  `grafana/k6:2.4.0` (ECR Public has no copy), so no CI job pulls from Docker Hub.

## Not changed

- The deploy still builds its own images from the commit; the images CI's `images` job builds are not the ones
  released.
- No release refuses to start while another migrate task runs: that needs `ecs:ListTasks`, which the deploy role
  does not have.
- No endpoint reports `APP_VERSION`, so the release compares the revisions ECS runs rather than a version the
  site serves.

## Amended 2026-12-22 by [0166](0166-only-the-push-run-releases-and-the-build-is-pinned.md)

Only the CI run started by the push to `main` counts.
