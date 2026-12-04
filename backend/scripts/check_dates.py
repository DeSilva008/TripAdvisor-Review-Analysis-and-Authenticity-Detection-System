import re, glob
from pipeline.scrape import DATE_RE
from config import DOCS_DIR

for path in sorted(glob.glob(str(DOCS_DIR / "*" / "or*.md"))):
    print("=" * 60)
    print(path)
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for line in lines:
        if DATE_RE.search(line):
            print("   ", repr(line.strip()[:110]))