import json
from importlib.resources import files


def messages(language: str | None = None):
    # English is the intentional product default on every operating system.
    # Other languages are explicit opt-ins; never infer from the user's region.
    chosen = (language or "en").lower().replace("_", "-")
    chosen = "zh-CN" if chosen.startswith("zh") else "es" if chosen.startswith("es") else "en"
    root = files("proxy_recovery").joinpath("locales")
    result = json.loads(root.joinpath("en.json").read_text(encoding="utf-8"))
    result.update(json.loads(root.joinpath(chosen + ".json").read_text(encoding="utf-8")))
    return result
