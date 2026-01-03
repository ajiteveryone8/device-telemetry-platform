#!/usr/bin/env bash
set -euo pipefail

echo "[localstack-init] Creating S3 bucket and SQS queue..."

awslocal s3 mb "s3://${S3_BUCKET}" 2>/dev/null || true
awslocal sqs create-queue --queue-name "${SQS_QUEUE_NAME}" >/dev/null || true

echo "[localstack-init] Done."
