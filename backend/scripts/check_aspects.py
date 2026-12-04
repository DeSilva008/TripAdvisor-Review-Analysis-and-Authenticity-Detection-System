import json, pandas as pd

df = pd.read_csv("reviews.csv"); df["review_id"] = df["review_id"].astype(str)
text_by_id = dict(zip(df["review_id"], df["text"]))
ASPECTS = ["food", "accommodation", "customer_care"]

recs = [json.loads(l) for l in open("aspects.jsonl", encoding="utf-8")]

print("mentioned counts out of", len(recs))
for a in ASPECTS:
    n = sum(1 for r in recs if r[a].get("mentioned"))
    sents = [r[a].get("sentiment") for r in recs if r[a].get("mentioned")]
    print(f"  {a:15} {n:3}  " + "  ".join(
        f"{s}={sents.count(s)}" for s in ["positive", "negative", "mixed"]))

print("\n--- failed quotes ---")
for r in recs:
    for a in ASPECTS:
        if r[a].get("quote_ok") is False:
            print("id", r["id"], "|", a)
            print("  QUOTE :", r[a]["quote"])
            print("  REVIEW:", text_by_id.get(str(r["id"]), "")[:400])

print("\n--- one full example ---")
r = recs[0]
print("REVIEW:", text_by_id.get(str(r["id"]), "")[:500])
print(json.dumps(r, indent=2, ensure_ascii=False))