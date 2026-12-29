#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
runner=(uv run --frozen --no-dev --python 3.12 python)
root=private/reviews-v1
if [[ ! -f "$root/queue.csv" || ! -f "$root/pool.jsonl" ]]; then
    if [[ -e "$root/annotations.sqlite" || -e "$root/versions" || -e "$root/queue.csv" || -e "$root/pool.jsonl" ]]; then
        echo "Incomplete review data. Restore the original queue and pool before starting." >&2
        exit 1
    fi
    echo "Preparing the public review pool for first use."
    "${runner[@]}" -m evals.reviews
fi
if ! curl -fsS --max-time 4 http://127.0.0.1:11434/api/tags | grep -q 'gemma3:1b'; then
    echo "Review lab can open. Auto-labelling needs ollama serve and ollama pull gemma3:1b."
fi
exec "${runner[@]}" -m lab.server
