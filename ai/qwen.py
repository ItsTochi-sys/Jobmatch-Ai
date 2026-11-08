from ollama import Client


OLLAMA_HOST = "http://127.0.0.1:12000"
MODEL = "qwen3:8b"

client = Client(host=OLLAMA_HOST)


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
        options={
            "temperature": temperature,
        },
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