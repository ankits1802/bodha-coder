set -euo pipefail

MIGRATION_MINUTES=30
ROLLOUT_MINUTES=15
POLL_SECONDS=15
API_FAMILIES=(api worker reader migrate bootstrap)
SERVICES=(api worker reader web)

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
declare -A revisions

decide() {
  "${PYTHON:-python3}" "$here/release.py" "$@"
}

not_released() {
  echo "Nothing was released." >&2
  exit 1
}

gate() {
  : "${TAG:?}" "${CI_REPOSITORY:?}"
  gh api --paginate --slurp "repos/${CI_REPOSITORY}/actions/workflows/ci.yml/runs?head_sha=${TAG}&per_page=100" \
    > "$work/workflow_runs.json" || not_released
  gh api --paginate --slurp "repos/${CI_REPOSITORY}/commits/${TAG}/check-runs?filter=all&per_page=100" \
    > "$work/check_runs.json" || not_released
  decide ci-gate --repository "$CI_REPOSITORY" --commit "$TAG" --workflow "$here/../../.github/workflows/ci.yml" \
    "$work/workflow_runs.json" "$work/check_runs.json" || not_released
}

image_of() {
  if [ "$1" = "web" ]; then
    echo "${ECR_WEB_REPOSITORY}:${TAG}"
  else
    echo "${ECR_API_REPOSITORY}:${TAG}"
  fi
}

plan() {
  local into="$1" name image
  : "${TAG:?}" "${TASK_FAMILY_PREFIX:?}" "${ECR_API_REPOSITORY:?}" "${ECR_WEB_REPOSITORY:?}"
  mkdir -p "$into"
  for name in "${API_FAMILIES[@]}" web; do
    image="$(image_of "$name")"
    aws ecs describe-task-definition --task-definition "${TASK_FAMILY_PREFIX}${name}" --output json \
      > "$into/${name}.live.json"
    decide task-definition --container "$name" --image "$image" --app-version "$TAG" "$into/${name}.live.json" \
      > "$into/${name}.json"
  done
}

register() {
  local name
  plan "$work"
  for name in "${API_FAMILIES[@]}" web; do
    revisions[$name]="$(aws ecs register-task-definition --cli-input-json "file://$work/${name}.json" \
      --query taskDefinition.taskDefinitionArn --output text)"
    echo "Registered ${revisions[$name]}"
  done
}

services_unchanged() {
  echo "Services were not changed." >&2
  exit 1
}

migrate() {
  local network deadline result
  network="awsvpcConfiguration={subnets=[${TASK_SUBNETS}],securityGroups=[${TASK_SECURITY_GROUP}],assignPublicIp=ENABLED}"
  aws ecs run-task --cluster "$ECS_CLUSTER" --task-definition "${revisions[migrate]}" --launch-type FARGATE \
    --network-configuration "$network" --output json > "$work/migration.json" || services_unchanged
  deadline=$((SECONDS + MIGRATION_MINUTES * 60))
  result="$(decide migration "$work/migration.json")" || services_unchanged
  while [ "${result%% *}" = "running" ]; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "The migrate task ${result#* } is still running after ${MIGRATION_MINUTES} minutes." >&2
      echo "Services were not changed. Re-run the deploy once that task has stopped." >&2
      exit 1
    fi
    sleep "$POLL_SECONDS"
    aws ecs describe-tasks --cluster "$ECS_CLUSTER" --tasks "${result#* }" --output json > "$work/migration.json" \
      || services_unchanged
    result="$(decide migration "$work/migration.json")" || services_unchanged
  done
  echo "Migrated with ${result#* }"
}

roll_out() {
  local name updated=()
  for name in "${SERVICES[@]}"; do
    if ! aws ecs update-service --cluster "$ECS_CLUSTER" --service "$name" --task-definition "${revisions[$name]}" \
      --query service.serviceName --output text > /dev/null; then
      echo "Updating ${name} failed after ${updated[*]:-no service} moved to ${TAG}. Re-run the deploy." >&2
      exit 1
    fi
    updated+=("$name")
    echo "Updated ${name} to ${revisions[$name]}"
  done
}

rollout_unread() {
  echo "Every service was moved to ${TAG}, but their rollout could not be read. Check the services in ECS." >&2
  exit 1
}

wait_for_rollout() {
  local deadline verdict name expected=()
  for name in "${SERVICES[@]}"; do
    expected+=(--expected "${name}=${revisions[$name]}")
  done
  deadline=$((SECONDS + ROLLOUT_MINUTES * 60))
  while true; do
    sleep "$POLL_SECONDS"
    aws ecs describe-services --cluster "$ECS_CLUSTER" --services "${SERVICES[@]}" --output json \
      > "$work/services.json" || rollout_unread
    decide rollout "${expected[@]}" "$work/services.json" > "$work/rollout.txt" || rollout_unread
    verdict="$(head -n 1 "$work/rollout.txt")"
    if [ "$verdict" = "done" ]; then
      tail -n +2 "$work/rollout.txt"
      return
    fi
    if [ "$verdict" = "failed" ]; then
      tail -n +2 "$work/rollout.txt" >&2
      echo "The release of ${TAG} failed: a service above is not running it. The migrations had already run." >&2
      exit 1
    fi
    if [ "$SECONDS" -ge "$deadline" ]; then
      tail -n +2 "$work/rollout.txt" >&2
      echo "Not every service finished rolling out ${TAG} within ${ROLLOUT_MINUTES} minutes." >&2
      exit 1
    fi
  done
}

check_ready() {
  local url="${SITE_URL%/}/api/health/ready"
  if ! curl --fail --silent --show-error --max-time 10 --retry 12 --retry-delay 5 --retry-all-errors \
    --output /dev/null "$url"; then
    echo "Every service runs ${TAG}, but ${url} is not ready." >&2
    exit 1
  fi
  echo "${url} is ready."
}

release() {
  : "${TAG:?}" "${ECS_CLUSTER:?}" "${TASK_SUBNETS:?}" "${TASK_SECURITY_GROUP:?}" "${SITE_URL:?}"
  register
  migrate
  roll_out
  wait_for_rollout
  check_ready
  echo "Released ${TAG}."
}

case "${1:-}" in
  gate)
    gate
    ;;
  plan)
    plan "${2:?usage: release.sh plan <directory>}"
    echo "Wrote the live and planned task definitions to ${2}; nothing was registered."
    ;;
  release)
    release
    ;;
  *)
    echo "usage: release.sh gate | plan <directory> | release" >&2
    exit 2
    ;;
esac
