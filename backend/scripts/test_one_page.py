import requests, pandas as pd

URL = "https://www.tripadvisor.com/Hotel_Review-g297895-d611903-Reviews-Pandanus_Beach_Resort_Spa-Bentota_Galle_District_Southern_Province.html"

key = str(pd.read_excel("api_keys.xlsx").iloc[0]["api_key"]).strip()

r = requests.get("https://api.zenrows.com/v1/", timeout=45, params={
    "url": URL,
    "apikey": key,
    "response_type": "markdown",
    "premium_proxy": "true",
})

print("status:", r.status_code, "| cost:", r.headers.get("Zenrows-Credits-Usage", "?"))

if r.status_code == 200:
    with open("test_page.md", "w", encoding="utf-8") as f:
        f.write(r.text)
    print("saved test_page.md,", len(r.text), "characters")
else:
    print(r.text[:500])