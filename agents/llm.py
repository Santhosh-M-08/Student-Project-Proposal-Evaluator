import os
import time

from config import OLLAMA_BASE_URL
from crewai import LLM


def get_llm():

    model = os.getenv(
        "LLM_MODEL",
        "ollama/qwen3:4b"
    )

    temperature = float(
        os.getenv("LLM_TEMPERATURE", "0.1")
    )

    settings = {
        "model": model,
        "temperature": temperature,
        "timeout": 300,
        "max_tokens": 1200
    }

    if model.startswith("ollama/"):

        settings["base_url"] = (
            OLLAMA_BASE_URL.rstrip("/") + "/v1"
        )

        settings["api_key"] = "ollama"

        settings["reasoning_effort"] = "none"

    return LLM(**settings)


if __name__ == "__main__":

    print("Testing LLM connection...")

    llm = get_llm()

    print("Model:", llm.model)
    print("Base URL:", getattr(llm, "base_url", None))

    start = time.perf_counter()

    response = llm.call(
        "Reply with only: LLM connection successful"
    )

    elapsed = time.perf_counter() - start

    print("\nResponse:", response)
    print(f"Response time: {elapsed:.2f} seconds")