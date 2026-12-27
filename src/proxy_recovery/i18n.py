import json
import locale
from importlib.resources import files


def messages(language: str | None = None):
    chosen = language or (locale.getlocale()[0] or "en")
    chosen = "zh-CN" if chosen.lower().replace("_", "-").startswith("zh") else "en"
    root = files("proxy_recovery").joinpath("locales")
    result = json.loads(root.joinpath("en.json").read_text(encoding="utf-8"))
    result.update(json.loads(root.joinpath(chosen + ".json").read_text(encoding="utf-8")))
    return result
