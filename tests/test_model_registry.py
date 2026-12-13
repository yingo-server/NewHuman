# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Model registry: unique ids that flatten providers, and ref resolution."""
from __future__ import annotations

from newhuman.providers import (
    load_model_registry, make_model_id, resolve_model_ref, upsert_model_registry,
    remove_model_registry,
)


def test_upsert_generates_unique_id_and_resolves(tmp_path):
    items = upsert_model_registry(tmp_path, {"model": "gpt-4o-mini", "provider": "p1"})
    mid = items[0]["id"]
    assert mid == "gpt-4o-mini"
    assert resolve_model_ref(tmp_path, mid) == ("p1", "gpt-4o-mini")


def test_explicit_id_and_label(tmp_path):
    upsert_model_registry(tmp_path, {"id": "fast", "model": "gpt-4o-mini", "provider": "p2", "label": "快"})
    assert load_model_registry(tmp_path)[0]["id"] == "fast"
    assert resolve_model_ref(tmp_path, "fast") == ("p2", "gpt-4o-mini")


def test_duplicate_id_regenerates(tmp_path):
    upsert_model_registry(tmp_path, {"model": "m", "provider": "p"})
    items = upsert_model_registry(tmp_path, {"model": "m", "provider": "p"})
    # same model name would collide; auto id must stay unique -> "m" already taken,
    # so the second upsert reuses id "m" (upsert semantics), not a duplicate row.
    assert len(items) == 1


def test_make_model_id_uniquifies():
    a = make_model_id("My Model")
    b = make_model_id("My Model", {a})
    assert a == "my-model" and b != a


def test_unregistered_ref_falls_back(tmp_path):
    assert resolve_model_ref(tmp_path, "plain-model", "default") == ("default", "plain-model")


def test_remove(tmp_path):
    upsert_model_registry(tmp_path, {"id": "x", "model": "m", "provider": "p"})
    assert remove_model_registry(tmp_path, "x")
    assert load_model_registry(tmp_path) == []
    assert not remove_model_registry(tmp_path, "x")


def test_llm_chain_resolves_registry_ids(tmp_path):
    from types import SimpleNamespace
    from newhuman.llm.client import LLMClient
    upsert_model_registry(tmp_path, {"id": "a", "model": "real-a", "provider": "p2"})
    upsert_model_registry(tmp_path, {"id": "b", "model": "real-b", "provider": "p3"})
    settings = SimpleNamespace(data_root=tmp_path, model_fallbacks="b,plain",
                               openai_base_url="http://x/v1", openai_api_key="k",
                               embed_model="a")
    client = LLMClient(settings, provider={"id": "default", "base_url": "http://x/v1", "api_key": "k"})
    chain = client._chain("a", "")
    assert chain[0] == ("p2", "real-a")
    assert ("p3", "real-b") in chain
    assert ("default", "plain") in chain
