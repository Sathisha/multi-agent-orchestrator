#!/bin/bash

# Start Ollama in the background.
/bin/ollama serve &
pid=$!

echo "Waiting for Ollama..."
while ! ollama list > /dev/null 2>&1; do
    sleep 1
done

# Guardrails are mandatory and fail closed: with the default llama_guard classifier,
# every agent run is blocked until this model is present. Pull it first.
GUARDRAILS_CLASSIFIER="${GUARDRAILS_CLASSIFIER:-llama_guard}"
GUARDRAILS_LLAMA_GUARD_MODEL="${GUARDRAILS_LLAMA_GUARD_MODEL:-llama-guard3:1b}"
if [ "$GUARDRAILS_CLASSIFIER" = "llama_guard" ]; then
    echo "Ollama ready. Pulling guardrail classifier ${GUARDRAILS_LLAMA_GUARD_MODEL}..."
    until ollama pull "$GUARDRAILS_LLAMA_GUARD_MODEL"; do
        echo "Pull of ${GUARDRAILS_LLAMA_GUARD_MODEL} failed; retrying in 10s"
        sleep 10
    done
fi

echo "Pulling default models..."
ollama pull nomic-embed-text
ollama pull llama3.2

echo "Models pulled. Ready to serve."
wait $pid
