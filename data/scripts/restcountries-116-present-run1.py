import os
import requests

base = os.environ["BASE_URL"]
url = base + "/v2/alpha/MA"
resp = requests.get(url)
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code} for {url}")
data = resp.json()

if "translations" not in data or not isinstance(data["translations"], dict):
    raise RuntimeError(f"missing translations field; top-level keys: {sorted(data.keys())}")

translations = data["translations"]
if "fa" not in translations:
    raise RuntimeError(f"missing translations['fa']; translation keys: {sorted(translations.keys())}")

got = translations["fa"]
expected = "المغرب"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"