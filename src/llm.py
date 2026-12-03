import json, os, time
from openai import OpenAI


def _load_dotenv(path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")):
    # load .env into os.environ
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

MODEL = os.environ.get("TRIFIX_MODEL", "gpt-5.4-mini")
EFFORT = os.environ.get("TRIFIX_EFFORT", "high")
_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI()
    return _client


def complete(system, user, retries=3):
    # the model's text reply
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    kwargs = {"model": MODEL, "messages": msgs, "reasoning_effort": EFFORT}
    last = None
    for attempt in range(retries):
        try:
            r = client().chat.completions.create(**kwargs)
            return r.choices[0].message.content or ""
        except TypeError:
            kwargs.pop("reasoning_effort", None)
        except Exception as e:
            last = e
            msg = str(e).lower()
            if "reasoning_effort" in msg or "unsupported" in msg:
                kwargs.pop("reasoning_effort", None)
                continue
            time.sleep(2 ** attempt)
    raise RuntimeError(f"LLM call failed after {retries} attempts: {last}")


def extract_code(text, lang="python"):
    # first fenced code block, else the whole reply
    fence = f"```{lang}"
    if fence in text:
        body = text.split(fence, 1)[1]
    elif "```" in text:
        body = text.split("```", 1)[1]
    else:
        return text.strip()
    return body.split("```", 1)[0].strip()


def extract_json(text):
    # JSON object in a reply
    s = extract_code(text, "json")
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        start, end = s.find("{"), s.rfind("}")
        return json.loads(s[start:end + 1])
