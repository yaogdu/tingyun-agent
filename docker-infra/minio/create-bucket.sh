set -eu

MINIO_ENDPOINT="${MINIO_ENDPOINT:-http://minio:9000}"

attempt=1
until mc alias set local "$MINIO_ENDPOINT" "${MINIO_ROOT_USER:-minioadmin}" "${MINIO_ROOT_PASSWORD:-minioadmin}"; do
  if [ "$attempt" -ge 30 ]; then
    echo "failed to connect minio at $MINIO_ENDPOINT"
    exit 1
  fi
  attempt=$((attempt + 1))
  sleep 2
done

mc mb --ignore-existing local/knowledge-docs
mc mb --ignore-existing local/langfuse
mc anonymous set none local/knowledge-docs
