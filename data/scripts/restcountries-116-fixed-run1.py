import os
import requests

url = os.environ["BASE_URL"].rstrip("/") + "/v2/alpha/MA"
resp = requests.get(url)
resp.raise_for_status()
data = resp.json()

if not isinstance(data, dict):
    raise RuntimeError(f"unexpected response type: status={resp.status_code}, type={type(data).__name__}")

translations = data.get("translations")
if not isinstance(translations, dict):
    raise RuntimeError(f"missing translations object: status={resp.status_code}, keys={list(data.keys())}")

if "fa" not in translations:
    raise RuntimeError(f"missing translations.fa: keys={list(translations.keys())}")

got = translations["fa"]
expected = "المغرب"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"