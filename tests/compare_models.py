"""Opt-in provider comparison using the same prompt and synthetic reference case."""
import json

from app import app  # Loads local environment settings.
from engine import EXTRACT, Extraction, Gateway, Issue, grounded, providers

CASE = {"resume": "Built an inventory app using Python and SQL.",
        "job": "Required technical skills: Python, SQL and Docker."}
GOLD = {"resume": {"python", "sql"}, "job": {"python", "sql", "docker"}}


def main():
    import os

    routes = providers()
    if not routes:
        raise SystemExit("Configure at least one priced route to compare models.")
    trace, results = [], []
    gateway = Gateway(trace, float(os.getenv("AI_BUDGET_USD", "0.05")))
    for route in routes:
        try:
            output, _ = gateway.call("Evaluation", [route], Extraction, EXTRACT, CASE)
        except Issue as exc:
            results.append({"provider": route.name, "status": exc.message})
            continue
        found = {field: set(grounded(getattr(output, field), CASE[field])) for field in GOLD}
        true_positive = sum(len(found[field] & GOLD[field]) for field in GOLD)
        predicted = sum(map(len, found.values()))
        results.append({"provider": route.name, "model": route.model,
                        "precision": round(true_positive / predicted, 3) if predicted else 0,
                        "recall": round(true_positive / sum(map(len, GOLD.values())), 3),
                        "exact_match": found == GOLD})
    print(json.dumps({"results": results, "trace": trace}, indent=2))


if __name__ == "__main__":
    main()
