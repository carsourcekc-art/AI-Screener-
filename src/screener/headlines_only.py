"""News delivery policy for the separate existing screener copy."""
import json
import re


def excluded_column(name):
    name = str(name)
    return ("digest" in name.lower()
            or bool(re.match(r"^News(?: \d+w)?(?: Summary| Description| Content| Article Text| Body)(?: |$)", name)))


def clean_story(value):
    """Keep headline identity and provenance without prose from news bodies."""
    if isinstance(value, list):
        return [clean_story(item) for item in value]
    if isinstance(value, dict):
        return {key: clean_story(item) for key, item in value.items()
                if str(key).lower() not in {"summary", "description", "snippet", "body", "article_text", "articlebody", "digest"}
                and not (str(key).lower() == "content" and isinstance(item, str))}
    return value


def headlines_frame(frame):
    out = frame.drop(columns=[name for name in frame if excluded_column(name)]).copy()
    # Saved news evidence can contain source descriptions inside JSON cells.
    for name in out:
        if "news" in name.lower() and "json" in name.lower():
            def clean(value):
                if not isinstance(value, str) or not value.strip():
                    return value
                try:
                    return json.dumps(clean_story(json.loads(value)), ensure_ascii=False)
                except (ValueError, TypeError):
                    return ""
            out[name] = out[name].map(clean)
    return out
