# NVIDIA provider via its OpenAI-compatible endpoint. Skipped
# automatically when NVIDIA_API_KEY is not set.
from providers import kilo

NAME = "NVIDIA"
BASE_URL = "https://integrate.api.nvidia.com/v1"
ENV_KEY = "NVIDIA_API_KEY"  # read via os.environ / .env only
MODELS = ["meta/llama-3.3-70b-instruct"]


def ask(messages, config, on_delta=None):
    return kilo.ask_with(NAME, BASE_URL, (ENV_KEY,), MODELS,
                         messages, config, on_delta)


def debug_info(config=None):
    return kilo.debug_info_for(NAME, BASE_URL, ENV_KEY, config)


def badge(model):
    return "FREE" if "free" in str(model).lower() else ""


__all__ = ["NAME", "BASE_URL", "ENV_KEY", "MODELS", "ask", "debug_info", "badge"]
