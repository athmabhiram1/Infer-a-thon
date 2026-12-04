from __future__ import annotations

import yaml

from scripts.prewarm import models_to_prewarm


def test_prewarm_models_are_selected_from_rules_and_local_cpu_roles() -> None:
    with open("rules.yaml", encoding="utf-8") as handle:
        rules = yaml.safe_load(handle)

    models = models_to_prewarm(rules)

    assert models == [rules["models"]["embed"], rules["models"]["rerank_cheap_alt"]]
    assert all("Guard" not in model and "27B" not in model for model in models)
