# Single entry point for model calls (TRIFIX_MODEL, TRIFIX_EFFORT).
import json, os, time
from openai import OpenAI


def _load_dotenv(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    # Read KEY=VALUE lines from trifix/.env into os.environ (no extra dependency)
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.removeprefix("export ").strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val


_load_dotenv()

MODEL =os.environ.get("TRIFIX_MODEL", "gpt-5.4-mini")
EFFORT = os.environ.get("TRIFIX_EFFORT", "high")
_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI()  # reads OPENAI_API_KEY
    return _client


def complete(system, user, retries=3):
    # Return the model's text reply
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    kwargs = {"model": MODEL, "messages": msgs, "reasoning_effort": EFFORT}
    last = None
    for attempt in range(retries):
        try:
            r = client().chat.completions.create(**kwargs)
            return r.choices[0].message.content or ""
        except TypeError:
            kwargs.pop("reasoning_effort", None)
        except Exception as e:  # rate limit, 5xx, network
            last = e
            msg = str(e).lower()
            if "reasoning_effort" in msg or "unsupported" in msg:
                kwargs.pop("reasoning_effort", None)
                continue
            time.sleep(2 ** attempt)
    raise RuntimeError(f"LLM call failed after {retries} attempts: {last}")


def extract_code(text, lang="python"):
    # Pull the first fenced code block out of a reply; else return the reply
    fence = f"```{lang}"
    if fence in text:
        body = text.split(fence, 1)[1]
    elif "```" in text:
        body = text.split("```", 1)[1]
    else:
        return text.strip()
    return body.split("```", 1)[0].strip()


def extract_json(text):
    # Pull a JSON object out of a reply (fenced or bare)
    s = extract_code(text, "json")
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        start, end = s.find("{"), s.rfind("}")
        return json.loads(s[start:end + 1])
