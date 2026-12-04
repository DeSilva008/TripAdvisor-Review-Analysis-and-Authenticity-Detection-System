import os, json, requests
from dotenv import load_dotenv
load_dotenv()

key = os.getenv("OPENROUTER_API_KEY", "")
MODEL = os.getenv("MODEL", "deepseek/deepseek-v4-flash-0731")

def try_it(label, extra):
    body = {"model": MODEL,
            "messages": [{"role": "user", "content": "Reply with the single word OK"}],
            "max_tokens": 2000}
    body.update(extra)
    print("=" * 60)
    print(label, "| sending max_tokens =", body["max_tokens"])
    r = requests.post("https://openrouter.ai/api/v1/chat/completions",
                      headers={"Authorization": f"Bearer {key}"},
                      json=body, timeout=90)
    if r.status_code != 200:
        print("status", r.status_code, r.text[:300]); return
    d = r.json()
    c = d["choices"][0]
    print("provider :", d.get("provider"))
    print("finish   :", c.get("finish_reason"))
    print("usage    :", d.get("usage"))
    print("content  :", repr(c["message"].get("content")))

try_it("A. plain", {})
try_it("B. no reasoning", {"reasoning": {"enabled": False}})
try_it("C. plain model slug", {"model": "deepseek/deepseek-chat"})