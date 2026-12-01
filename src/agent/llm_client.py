import os
from groq import Groq


_client = None


def get_client():
    global _client

    if _client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is missing")

        _client = Groq(api_key=api_key)

    return _client


def chat_completion(messages, tools=None):
    model = os.getenv("GROQ_MODEL")

    if not model:
        raise RuntimeError("GROQ_MODEL is missing")

    kwargs = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 4096,
    }

    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    return get_client().chat.completions.create(**kwargs)