#!/usr/bin/env bash
# LEGACY_SUBMIT_GUARD_ADV108: direct AWS Batch submission disabled; use scripts/campaign submit
echo "ERROR: legacy direct AWS Batch submission is disabled (ADV-108). Use: scripts/campaign submit <campaign> --block <block>" >&2
exit 2
# Submit one placement-census cell block as an AWS Batch array.
# NORO-VENUE-02 arms: ESCORT_DELAY_HOURS (order->admission delay;
# 0 = instant-admission baseline) -> _k<delay> cell label.
# NORO-DETECT-01 arms: SYMPTOMATIC_ORDER_TRIGGER (onset = labelled
# baseline -> _onset label; presenting_sign -> _w$CLINIC_WAIT_HOURS
# label, escort stays k=1 across arms).
#
# One submission per cell block: child i runs the tier run whose
# run.random_seed equals SEEDS[i] through venue_census_entrypoint and
# uploads one run zip per cell under
# S3_PREFIX/<cell_label>/<run_id>.zip, where cell_label is PLATFORM_ID
# when set (classic/mega post-mutations share the spirit tier) else TIER.
# The zip carries summary.json in the campaign layout plus venue.json.gz
# with the emesis x confinement join, per-host timelines, confinement
# events and zone classification.
#
# Canary runs are single (non-array) jobs whose container override
# passes --index <flat cell index>; the array-index env var is reserved
# on Batch.
set -euo pipefail

USAGE="usage: submit_venue_census.sh <bucket> [region] [queue] [job-definition]"
BUCKET="${1:?$USAGE}"
AWS_REGION="${2:-us-east-1}"
JOB_QUEUE="${3:-picard-campaign-queue}"
JOB_DEFINITION="${4:-picard-venue-census}"

TIER="${TIER:-fl_spr_12d}"
SEEDS="${SEEDS:-8105,8114,8124,8129,8132,8135,8137,8148,8156,8158,8159,8106}"
PLATFORM_ID="${PLATFORM_ID:-}"
NUM_AGENTS="${NUM_AGENTS:-0}"
ESCORT_DELAY_HOURS="${ESCORT_DELAY_HOURS:-1}"
SYMPTOMATIC_ORDER_TRIGGER="${SYMPTOMATIC_ORDER_TRIGGER:-}"
CLINIC_WAIT_HOURS="${CLINIC_WAIT_HOURS:-6}"
MANIFEST="${MANIFEST:-picard_framework/runs/mega_cruise_campaign/noro_dose_refit_01_manifest.json}"
PATHOGEN_ID="${PATHOGEN_ID:-norwalk_gi}"
S3_PREFIX="${S3_PREFIX:-s3://${BUCKET}/campaign/noro_detect_01/}"
if [ -n "$SYMPTOMATIC_ORDER_TRIGGER" ]; then
  if [ "$SYMPTOMATIC_ORDER_TRIGGER" = onset ]; then
    ARM_SUFFIX="_onset"
  else
    ARM_SUFFIX="_w${CLINIC_WAIT_HOURS}"
  fi
else
  ARM_SUFFIX="_k${ESCORT_DELAY_HOURS}"
fi
CELL_LABEL="${PLATFORM_ID:-$TIER}${ARM_SUFFIX}"
JOB_NAME="${JOB_NAME:-picard-venue-census-${CELL_LABEL}-$(date +%Y%m%d-%H%M%S)}"
AWS_PROFILE="${AWS_PROFILE:-picard}"
export AWS_PROFILE

# Array size is the seed count; the entrypoint resolves each seed to the
# tier's run index itself.
ARRAY_SIZE="$(awk -F',' '{print NF}' <<<"$SEEDS")"

echo "Submitting venue census array:"
echo "  name        : $JOB_NAME"
echo "  manifest    : $MANIFEST"
echo "  tier        : $TIER"
echo "  seeds       : $SEEDS (array size $ARRAY_SIZE)"
echo "  platform_id : ${PLATFORM_ID:-<tier default>}"
echo "  num_agents  : $NUM_AGENTS"
echo "  escort k    : $ESCORT_DELAY_HOURS"
echo "  trigger     : ${SYMPTOMATIC_ORDER_TRIGGER:-<unset — k arm>}"
echo "  clinic wait : ${CLINIC_WAIT_HOURS}h (sign arms)"
echo "  cell label  : $CELL_LABEL"
echo "  pathogen    : $PATHOGEN_ID"
echo "  prefix      : $S3_PREFIX"
echo "  queue       : $JOB_QUEUE"
echo "  jobdef      : $JOB_DEFINITION"

# submit-job's --parameters shorthand splits comma lists (the seeds)
# and rejects empty values, so the cell goes in as a literal argv via
# --container-overrides instead of Ref:: parameter substitution.
read -r -d '' SUBMIT_JSON <<JSON || true
{
  "jobName": "$JOB_NAME",
  "jobQueue": "$JOB_QUEUE",
  "jobDefinition": "$JOB_DEFINITION",
  "arrayProperties": {"size": $ARRAY_SIZE},
  "containerOverrides": {
    "command": [
      "deploy/aws/venue_census_entrypoint.py",
      "--s3-prefix", "$S3_PREFIX",
      "--manifest", "$MANIFEST",
      "--pathogen-id", "$PATHOGEN_ID",
      "--tier", "$TIER",
      "--seeds", "$SEEDS",
      "--escort-delay-hours", "$ESCORT_DELAY_HOURS"
    ]
  },
  "parameters": {
    "s3_prefix": "$S3_PREFIX",
    "manifest": "$MANIFEST",
    "pathogen_id": "$PATHOGEN_ID",
    "tier": "$TIER",
    "seeds": "$SEEDS",
    "num_agents": "$NUM_AGENTS",
    "escort_delay_hours": "$ESCORT_DELAY_HOURS",
    "symptomatic_order_trigger": "${SYMPTOMATIC_ORDER_TRIGGER:-none}",
    "clinic_wait_hours": "$CLINIC_WAIT_HOURS"
  }
}
JSON
SUBMIT_JSON="$(python3 -c "
import json, sys
j = json.loads(sys.stdin.read())
cmd = j['containerOverrides']['command']
if '$PLATFORM_ID':
    cmd += ['--platform-id', '$PLATFORM_ID']
    j['parameters']['platform_id'] = '$PLATFORM_ID'
if int('$NUM_AGENTS' or 0):
    cmd += ['--num-agents', '$NUM_AGENTS']
if '$SYMPTOMATIC_ORDER_TRIGGER':
    cmd += ['--symptomatic-order-trigger', '$SYMPTOMATIC_ORDER_TRIGGER']
    if '$SYMPTOMATIC_ORDER_TRIGGER' != 'onset':
        cmd += ['--clinic-wait-hours', '$CLINIC_WAIT_HOURS']
print(json.dumps(j))
" <<<"$SUBMIT_JSON")"

aws batch submit-job \
  --region "$AWS_REGION" \
  --cli-input-json "$SUBMIT_JSON"
