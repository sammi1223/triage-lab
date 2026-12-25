"""Small, inspectable TF-IDF nearest-neighbor classifier."""
import json
import math
import re
from collections import Counter
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("examples.json").read_text(encoding="utf8"))
LABELS = tuple(DATA["train"])
REVIEW = "Review"
STOP = set("a an the on between at to of is are my i not for from did in after was and or".split())


def tokens(text):
    return [word for word in re.findall("[a-z0-9]+", text.lower()) if word not in STOP]


class Router:
    def __init__(self, samples):
        rows = [(label, text) for label, texts in samples.items() for text in texts]
        df = Counter(term for _, text in rows for term in set(tokens(text)))
        self.idf = {t: 1 + math.log((1 + len(rows)) / (1 + n)) for t, n in df.items()}
        self.rows = [(label, text, self.vector(text)) for label, text in rows]

    def vector(self, text):
        v = {t: count * self.idf[t] for t, count in Counter(tokens(text)).items() if t in self.idf}
        norm = math.hypot(*v.values())
        return {t: weight / norm for t, weight in v.items()}

    def route(self, text, threshold=0.36):
        query = self.vector(text)
        best = {}
        for label, example, vector in self.rows:
            shared = query.keys() & vector.keys()
            score = min(1.0, math.fsum(query[t] * vector[t] for t in shared))
            if label not in best or score > best[label]["score"]:
                best[label] = dict(label=label, score=score, example=example, shared=sorted(shared))
        ranked = sorted(best.values(), key=lambda x: -x["score"])
        top, second = ranked[:2]
        reason = "match"
        if not query:
            reason = "no known terms"
        elif top["score"] < threshold:
            reason = "weak match"
        elif top["score"] - second["score"] < 0.10:
            reason = "close scores"
        return dict(label=top["label"] if reason == "match" else REVIEW,
                    reason=reason, ranked=ranked)


ROUTER = Router(DATA["train"])


def evaluate(threshold=0.36):
    cases = []
    for expected, text in DATA["holdout"]:
        predicted = ROUTER.route(text, threshold)["label"]
        cases.append(dict(text=text, expected=expected, predicted=predicted))
    routed = [row for row in cases if row["predicted"] != REVIEW]
    correct = sum(row["expected"] == row["predicted"] for row in routed)
    return dict(total=len(cases), routed=len(routed), correct=correct,
                exact=sum(row["expected"] == row["predicted"] for row in cases),
                cases=cases)


if __name__ == "__main__":
    for threshold in (0.2, 0.36, 0.60):
        result = evaluate(threshold)
        result.pop("cases")
        print(threshold, result)
