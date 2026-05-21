from __future__ import annotations

import json
import os
from typing import Literal

from openai import OpenAI

Category = Literal["product", "core_backend", "infra", "tests", "config"]

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "cache", "file_classifications.json")

CATEGORY_WEIGHTS: dict[Category, int] = {
    "product": 5,
    "core_backend": 4,
    "infra": 3,
    "tests": 2,
    "config": 1,
}

SYSTEM_PROMPT = """You are classifying file paths from the PostHog open-source analytics platform repository.

Classify each file path into exactly one of these categories:
- product: Frontend components, API endpoints, billing, auth, feature flags, ee/ enterprise features, products/*/frontend/, products/*/backend/ views/serializers
- core_backend: Business logic, data models, service methods, ingestion pipeline, query engine, posthog/models/, products/*/backend/ (non-view logic)
- infra: Database migrations, utils, caching, queues, internal helpers, rust/, nodejs/, common/, posthog/utils*
- tests: Any test files — tests/ directories, *_test.py, *.test.ts, *.spec.ts, conftest.py
- config: CI/CD configs, scripts, docs, bin/, *.yaml, *.json config files, Dockerfiles, terraform/, linting configs

Return ONLY valid JSON: {"classifications": [{"path": "...", "category": "..."}]}"""


class FileClassifier:
    def __init__(self, api_key: str) -> None:
        self.client = OpenAI(api_key=api_key)
        self._cache: dict[str, str] = self._load_cache()

    def _load_cache(self) -> dict[str, str]:
        if os.path.exists(CACHE_PATH):
            with open(CACHE_PATH) as f:
                return json.load(f)
        return {}

    def _save_cache(self) -> None:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        with open(CACHE_PATH, "w") as f:
            json.dump(self._cache, f, indent=2, sort_keys=True)

    def classify(self, file_paths: list[str]) -> dict[str, Category]:
        uncached = [p for p in file_paths if p not in self._cache]

        if uncached:
            print(f"Classifying {len(uncached)} new file paths via GPT-4o...")
            batch_size = 100
            for i in range(0, len(uncached), batch_size):
                batch = uncached[i : i + batch_size]
                self._classify_batch(batch)
            self._save_cache()

        return {p: self._cache.get(p, "config") for p in file_paths}

    def _classify_batch(self, paths: list[str]) -> None:
        user_content = "\n".join(paths)
        response = self.client.chat.completions.create(
            model="gpt-4o",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0,
        )
        raw = response.choices[0].message.content or "{}"
        try:
            data = json.loads(raw)
            for item in data.get("classifications", []):
                path = item.get("path", "")
                category = item.get("category", "config")
                if category not in CATEGORY_WEIGHTS:
                    category = "config"
                if path:
                    self._cache[path] = category
        except json.JSONDecodeError:
            # Fall back: mark all as config so they get weight 1 rather than crashing
            for path in paths:
                self._cache.setdefault(path, "config")
