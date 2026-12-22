#!/bin/bash
# Starts Llama Prompt Guard 2 on Text Embeddings Inference (compose profile "prompt-guard").
# Meta's config.json has no label names, and the server refuses a classifier without them,
# so the model is downloaded here and the labels are added before the server starts.
set -euo pipefail

MODEL="${GUARDRAILS_PROMPT_GUARD_MODEL:-meta-llama/Llama-Prompt-Guard-2-86M}"
DIR="${PROMPT_GUARD_DATA_DIR:-/data}/${MODEL//\//--}"

if [ ! -f "$DIR/.complete" ]; then
    if [ -z "${HF_TOKEN:-}" ]; then
        echo "Set HF_TOKEN in .env: accept the licence at https://huggingface.co/$MODEL, then create a read token" >&2
        exit 1
    fi
    mkdir -p "$DIR"
    for file in config.json tokenizer.json model.safetensors; do
        echo "Downloading $MODEL/$file"
        # The token goes in through stdin, so it doesn't show in the process list.
        curl --fail --silent --show-error --location --retry 3 --config - --output "$DIR/$file" \
            "${HF_ENDPOINT:-https://huggingface.co}/$MODEL/resolve/main/$file" <<< "header = \"Authorization: Bearer $HF_TOKEN\""
    done
    if ! grep -q '"id2label"' "$DIR/config.json"; then
        # Class 1 is the malicious one (Meta's own inference code reads index 1).
        sed -i '0,/{/s//{"id2label": {"0": "BENIGN", "1": "MALICIOUS"}, "label2id": {"BENIGN": 0, "MALICIOUS": 1},/' "$DIR/config.json"
    fi
    touch "$DIR/.complete"
fi

unset HF_TOKEN
exec text-embeddings-router --model-id "$DIR" --port 80 --json-output
