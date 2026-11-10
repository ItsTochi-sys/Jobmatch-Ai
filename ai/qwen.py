"""Shared Ollama settings and the chat helper used by the generators.

Every chat call in the app uses the same NUM_CTX. Ollama reloads the
model (about 7 seconds) whenever a call asks for a different context
size, so mixing sizes between modules slows every analysis down.
"""

import os

from ollama import Client


OLLAMA_HOST = os.getenv(
    "JOBMATCH_OLLAMA_HOST",
    "http://127.0.0.1:12000",
)
MODEL = os.getenv(
    "JOBMATCH_MODEL",
    "qwen3:8b",
)

# Guardrails against runaway generation. Without num_predict, Ollama
# keeps generating through "context shift" when the model falls into a
# repetition loop, so one call can run for many minutes.
NUM_CTX = 8192          # long resume + job + full JSON answer fit
NUM_PREDICT = 4096      # hard cap on output tokens per call
REQUEST_TIMEOUT_S = 180 # client-side safety net (seconds)

client = Client(
    host=OLLAMA_HOST,
    timeout=REQUEST_TIMEOUT_S,
)


def model_options(
    temperature: float = 0.0,
    **extra,
) -> dict:
    """Options every chat call should send (same NUM_CTX everywhere)."""
    return {
        "temperature": temperature,
        "num_ctx": NUM_CTX,
        "num_predict": NUM_PREDICT,
        **extra,
    }


def ask_qwen(
    prompt: str,
    temperature: float = 0.0,
    think: bool = False,
) -> str:
    """
    Send a prompt to Qwen through Ollama.

    For structured JSON generation, thinking is disabled so that
    Qwen does not return a reasoning trace instead of JSON.
    """

    response = client.chat(
        model=MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt,
            }
        ],
        options=model_options(temperature),
        think=think,
    )

    message = response.get("message", {})
    content = message.get("content", "")

    if not isinstance(content, str):
        raise ValueError(
            "Qwen returned a non-string message content."
        )

    return content.strip()


if __name__ == "__main__":
    print("Testing Qwen3:8B connection...")
    print(f"Ollama: {OLLAMA_HOST}")
    print(f"Model:  {MODEL}")
    print()

    result = ask_qwen(
        "Respond with exactly: JobMatch AI Qwen connection successful.",
        temperature=0.0,
        think=False,
    )

    print(result)
