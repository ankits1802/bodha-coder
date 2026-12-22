# 0166 Only the CI run of the push to main releases, and the build is pinned

Date: 2026-12-22

Amends [0146](0146-releases-gated-on-ci-and-checked-after-rollout.md).

## Context

The gate took the latest check run of each job on the commit, whichever event started it. 68e97cdf was released on its
pull request's run, before the run of its push to `main` ended with a failed browser test. The build also took base
images, BuildKit and setuptools by names whose content can change.

## Decision

- **Gate.** `release.sh gate` also reads the runs of `ci.yml` for the commit. Only check runs of a run with event
  `push` on `main` count.
- **Pins.** The base images, the break-glass image and BuildKit are named by digest. setuptools is installed at one
  version and hash, without build isolation, and removed again.
- **Alerts** (`infra/tofu/modules/watch/security.tf`). The alerts topic is told of a change to Bodha's keys, bucket
  policies or trail, of a command run in a container, of a failed backup, and of errors in the mail intake function.
  The message names the action, who did it and when.
- **Database log.** `log_error_verbosity = terse` leaves out the DETAIL line, which can show a refused row.
- **Session.** A page that has handed its session to the next one no longer renews it. The failed test had found that
  a person who switched practice could be signed out.

## Consequences

- A release waits for the push run, so a commit already green as a pull request is tested once more.
- Digests are raised by hand, together with the tag beside them.
- Python packages stay pinned by version without hashes.
