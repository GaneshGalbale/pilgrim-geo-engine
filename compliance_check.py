import glob
import re
import sys

NEGATION = r"(?:not|no|never|cannot|can't|doesn't|does not|won't|will not|don't|do not|avoid|without)\s+(?:\w+\s+){0,3}"

RULES = [
    ("cure claim", r"\bcures?\b"),
    ("guarantee claim", r"\bguaranteed?\b"),
    ("medical treatment claim", r"\b(?:treats?|heals?|reverses?)\s+(?:alopecia|baldness|pattern\s+baldness|hair\s+loss)\b"),
    ("clinically proven claim", r"\bclinically\s+proven\s+to\s+(?:cure|stop|regrow|reverse)\b"),
    ("regrowth promise", r"\b(?:will|can|helps?)\s+regrow\s+(?:lost\s+)?hair\b"),
]


def check_text(text):
    issues = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for label, pattern in RULES:
            for match in re.finditer(pattern, line, flags=re.IGNORECASE):
                prefix = line[max(0, match.start() - 40) : match.start()]
                if re.search(NEGATION + r"$", prefix, flags=re.IGNORECASE):
                    continue
                issues.append((lineno, label, match.group(0), line.strip()[:120]))
    return issues


def main():
    files = sorted(glob.glob("output/content/*.md"))
    if not files:
        print("No draft files found in output/content/.")
        return 1

    total_issues = 0
    for path in files:
        with open(path, "r") as f:
            issues = check_text(f.read())
        if issues:
            total_issues += len(issues)
            for lineno, label, term, snippet in issues:
                print(f"FAIL {path}:{lineno} [{label}: '{term}'] -> {snippet}")
        else:
            print(f"PASS {path}")

    return 1 if total_issues else 0


if __name__ == "__main__":
    sys.exit(main())
