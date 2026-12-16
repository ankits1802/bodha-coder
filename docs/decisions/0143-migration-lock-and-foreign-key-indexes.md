# 0143 One migration run at a time, a transaction for each migration, an index for every foreign key, and 0056 questions within 300 characters

Date: 2026-12-17

## Context

The 17 December audit found four things about how the release's migrations run and what they leave behind:

- **One transaction for every pending migration.** `alembic/env.py` opened one transaction around the whole upgrade.
  The release after 0051 runs 0052 to 0058, so every lock 0052, 0053, 0055 and 0057 take on `practices`, `users`,
  `notes`, `analyses` and the rule tables would have been held until the last of them committed, with each one's
  `SET LOCAL lock_timeout` lasting as long. 0058's `autocommit_block` then committed everything before it at once
  and ran the rest in a second transaction, so a failure after 0058 rolled back 0058's stamp in `alembic_version`
  while its index stayed.
- **Nothing kept two runs apart.** The release waits 10 minutes for the migrate task and then stops while the task
  goes on; a second release started then runs `alembic upgrade head` beside the first.
- **150 foreign keys with no index the key's check can use.** Deleting a row that other tables refer to, or changing
  its key, makes Postgres look for the referring rows; with no index led by the key's columns it reads each of those
  tables whole, once for every deleted row (a practice purge, a removed membership or rule).
- **0056 could write a question the rules page cannot save.** It joins a combined rule's retired parts into one
  question. Three parts with eight vital-sign systems come to 317 characters; an edit allows 300, so editing that
  rule is refused until someone shortens it. 0056 has never run on production.

## Choice

### One migration run at a time

`env.py` takes the session advisory lock `migrations` (`pg_try_advisory_lock(hashtextextended('migrations', 0))`,
the key scheme of `core/db.py`) before alembic reads `alembic_version`, and commits before configuring alembic, so
alembic owns every transaction after it. A run that finds the lock taken stops at once with "another migration run
holds the migration lock; this run changed nothing"; the alembic command exits 255 and the release stops before any
service changes. The connection uses no pool, so closing it, after success or failure, releases the lock.

It tries rather than waits. A run waiting for the lock would hold a snapshot, and the first run's `CONCURRENTLY`
builds wait for every older snapshot in the database, so the two would wait on each other until Postgres ended one
of them, possibly the first.

### A transaction for each migration

`transaction_per_migration=True`. Each migration and its stamp in `alembic_version` commit together, so its locks
and its `SET LOCAL lock_timeout` end with it, and a failure leaves `alembic_version` at the last migration that
committed, with that migration's changes in place. The next release starts at the one that failed.

0058 under this setting: its `autocommit_block` commits its own transaction, empty at that point, builds the index
outside a transaction, and opens a new one, where alembic stamps 0058 and commits. 0058 no longer commits the
migrations before it, and a failure after it keeps its stamp. A test runs the real `env.py` and the real 0058 between
stand-in migrations, in a database of its own: a migration failing after 0058 leaves `alembic_version` at the one
before it, with 0058's index valid; an invalid index a failed build left is dropped and built again; and a run
started while the lock is held changes nothing.

This changes what [0095](0095-two-plans.md) said of `env.py`: "runs the whole upgrade in one transaction". Its
reasoning about 0043 holding the lock on `practices` until the release's migrations commit now holds for 0043's
own transaction.

### An index for every foreign key

The list is taken from the models: every foreign key whose columns are not the leading columns of the primary key,
a unique constraint or an index the key's check can use. A partial index counts only when its condition is
`<column> IS NOT NULL`, which every row the check looks for meets. That gives 151 keys on 75 tables, against the
audit's 150:

- **Three more:** the two-column keys `(user_id, realm)` of `organization_memberships`, `practice_memberships` and
  `user_identities`. Each table has a unique constraint that starts with `user_id` and goes on with another
  column, which the audit counted as covering the key. The rule here asks for all of a key's columns, and these
  tables are small.
- **Two fewer:** `notes.project_id` and `passages.cluster_id`. Their partial indexes `ix_notes_project` and
  `ix_passages_cluster` hold every row whose key is set, so the check uses them.

Migration 0061 builds each `CONCURRENTLY IF NOT EXISTS` in an `autocommit_block`, after dropping an invalid index of
the same name, as 0058 does; its downgrade drops them `CONCURRENTLY`. The names follow the models' naming
convention, `ix_<table>_<column>`, with every column for a two-column key; the longest is 47 characters. The models
declare the same indexes in one module, `models/foreign_key_indexes.py`, imported once from `models/__init__.py`, so
the model files stay as they are. A test fails while any foreign key in the models has no such index, and while an
index of that module is not the only one serving its key.

How long the build may take, and how the release waits for it, is in
[DEPLOY, Releases that build indexes](../DEPLOY.md#releases-that-build-indexes): one to three minutes at today's
sizes.

### 0056 questions within 300 characters

A combination whose joined question would be longer than 300 characters is not joined: 0056 leaves it combined and
turns each of its retired parts into a question of its own, the way it already treats a combination it cannot join,
and deletes its hits in open projects. 0056 is fixed in place, since it has never run on production. A test checks
that every question the conversion writes passes the check an edit makes. This changes one line of
[0131](0131-system-wise-checks-and-note-rules.md#migration-0056): "becomes one question" holds when that question
fits in 300 characters.

## What to expect

- A release whose migrate task fails leaves the earlier migrations of that release applied. Every migration already
  works with the code one release back, so the old tasks keep serving them.
- A second migrate task started while one runs exits at once with code 255, changing nothing.
- Deletes and key changes on referenced rows use an index. Each insert into the 75 tables now also writes one more
  index entry per key, a small cost at these sizes.

## Risks

- **A part-way release.** Between a failed migrate task and the next release, the database is ahead of the old
  code by the migrations that committed. Once 0056 has committed and until the new API serves, the old API answers
  500 on a project's rules page. Under one transaction a failure before 0058 rolled 0056 back; now a release that
  stops after 0056 leaves that page failing until a release gets through.
- **A long build.** 0061 waits for the transactions writing each table it indexes. A table of several million
  rows, or a long transaction, makes it slower; it never blocks writes.
- **Foreign keys added on other branches.** A key added without an index fails the coverage test once merged; an
  index added beside a key that 0061 already indexes fails the test that each index of `foreign_key_indexes.py` is
  the only one serving its key.

## Not done

- The release now waits up to 30 minutes for the migrate task
  ([0146](0146-releases-gated-on-ci-and-checked-after-rollout.md)). Refusing to start a release while a migrate task
  runs needs `ecs:ListTasks` on the deploy role and is not done; a second run stops at the migration lock and
  changes nothing.

## Amends

- [0095](0095-two-plans.md): `env.py` no longer runs the whole upgrade in one transaction.
- [0131](0131-system-wise-checks-and-note-rules.md): 0056 joins a combination's parts only when the question fits in
  300 characters.
