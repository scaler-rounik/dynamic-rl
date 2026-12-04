"""Clones that read through POST (Uber's /getStoreV1) and clones whose data is a local file, not in git (Uber)."""

from __future__ import annotations

import json

import pytest

from world_driver import harbor
from world_driver.readiness import POST_READ, Checker
from world_driver.registry import load_registry


def test_post_read_names():
    reads = ["/api/getStoreV1", "/api/eats/getFeedV1", "/api/searchDeliveryAddressesV1", "/api/listTrips",
             "/api/getCatalogPresentationV2"]
    writes = ["/api/recordSearchV1", "/api/updateCartV1", "/api/rider/trips", "/api/getaway", "/api/forgetMe"]
    assert all(POST_READ.search(p) for p in reads)
    assert not any(POST_READ.search(p) for p in writes)


def _checker(spec):
    c = Checker.__new__(Checker)  # no clone needed for building bodies
    c.spec = spec
    return c


def test_post_body_fills_from_the_target_row_and_keeps_the_example():
    spec = {"paths": {"/api/getStoreV1": {"post": {"requestBody": {"content": {"application/json": {
        "schema": {"$ref": "#/components/schemas/GetStore"},
        "example": {"storeUuid": "example-store", "diningMode": "DELIVERY"}}}}}}},
        "components": {"schemas": {"GetStore": {"type": "object", "required": ["storeUuid"],
                                                "properties": {"storeUuid": {"type": "string"},
                                                               "diningMode": {"type": "string"}}}}}}
    bag = {"storeuuid": "s-42"}

    def val(name):
        return bag.get(name) if bag.get(name) is not None else bag.get(name.lower().replace("_", ""))

    assert _checker(spec).post_body("/api/getStoreV1", val) == {"storeUuid": "s-42", "diningMode": "DELIVERY"}


def test_post_body_needs_every_required_property():
    spec = {"paths": {"/api/getMenuItemV1": {"post": {"requestBody": {"content": {"application/json": {
        "schema": {"type": "object", "required": ["menuItemUuid"], "properties": {"menuItemUuid": {}}}}}}}}}}
    assert _checker(spec).post_body("/api/getMenuItemV1", lambda _n: None) is None
    spec_nobody = {"paths": {"/api/getFeedV1": {"post": {}}}}
    assert _checker(spec_nobody).post_body("/api/getFeedV1", lambda _n: None) == {}


def test_seed_db_is_resolved_and_read_without_writing(tmp_path):
    repo = tmp_path / "dynamic-rl" / "rl_x" / "backend" / "data"
    repo.mkdir(parents=True)
    (repo / "data.db").write_bytes(b"SQLite format 3\x00fake")
    reg = tmp_path / "w" / "clones.yaml"
    reg.parent.mkdir()
    reg.write_text("rl_x@tasks:\n  url: http://localhost:3199\n  repo_path: ../dynamic-rl/rl_x\n"
                   "  seed_db: ../dynamic-rl/rl_x/backend/data/data.db\n")
    e = load_registry(reg)["rl_x@tasks"]
    assert e.seed_db == str((repo / "data.db").resolve()) and e.sandbox_ref is None
    before = sorted(p.name for p in repo.iterdir())
    assert harbor.seed_bytes(e).startswith(b"SQLite format 3")
    assert sorted(p.name for p in repo.iterdir()) == before  # nothing created next to the repo's file
    (repo / "data.db-wal").write_bytes(b"x")  # the repo's own app is writing: refuse a torn copy
    with pytest.raises(RuntimeError, match="not empty"):
        harbor.seed_bytes(e)


def test_an_api_uuid_field_matches_an_id_column():
    """Uber's POST /getStoreV1 takes {"storeUuid"}; the row has store_id. Both name the same id."""
    spec = {"paths": {"/api/getStoreV1": {"post": {"requestBody": {"content": {"application/json": {
        "schema": {"type": "object", "required": ["storeUuid"], "properties": {"storeUuid": {}}}}}}}}}}
    c = _checker(spec)
    c.gets, c.post_reads, c.bodies, c.writers, c.templates = [], ["/api/getStoreV1"], {}, set(), {}
    c.bag = lambda _t, row: dict(row) | {"storeid": row["store_id"]}
    keys = c.endpoints("eats_store_reviews", {"store_id": "s-42", "text": "Great"})
    assert [c.bodies[k] for k in keys] == [("/api/getStoreV1", {"storeUuid": "s-42"})]


def test_nested_body_fields_are_filled():
    spec = {"paths": {"/api/getCatalogPresentationV2": {"post": {"requestBody": {"content": {"application/json": {
        "schema": {"type": "object", "required": ["storeFilters"], "properties": {
            "storeFilters": {"$ref": "#/components/schemas/StoreFilters"}}}}}}}}},
        "components": {"schemas": {"StoreFilters": {"type": "object", "required": ["storeUuid"], "properties": {
            "storeUuid": {}, "sectionUuids": {"type": "array"}}}}}}
    bag = {"storeid": "s-42"}

    def val(name):
        n = name.lower()
        return bag.get(n) if bag.get(n) is not None else (bag.get(n[:-4] + "id") if n.endswith("uuid") else None)

    assert _checker(spec).post_body("/api/getCatalogPresentationV2", val) == {"storeFilters": {"storeUuid": "s-42"}}


def test_the_proxy_remembers_only_reads(tmp_path):
    from world_driver.proxy import read_like, remember_read

    assert read_like("/api/go/graphql", {"operationName": "Products", "query": "query Products { x }"}) == "Products"
    assert read_like("/api/go/graphql", {"operationName": "Book", "query": "mutation Book { x }"}) is None
    assert read_like("/api/graphql", {"query": "{ x }"}) is None  # no operation name: cannot tell, not recorded
    assert read_like("/api/getStoreV1", {"storeUuid": "s"}) == "getStoreV1"
    assert read_like("/api/rider/trips", {"pickup": "a"}) is None
    rec = tmp_path / "web_reads.json"
    body = {"operationName": "Products", "variables": {"pickup": [40.7, -73.9]}, "query": "query Products { x }"}
    remember_read(rec, "/api/go/graphql", body, "Products")
    remember_read(rec, "/api/go/graphql", body, "Products")  # the same read twice: kept once
    saved = json.loads(rec.read_text())
    assert len(saved) == 1 and saved[0]["op"] == "Products" and saved[0]["body"] == body


def test_remembered_reads_join_every_check(tmp_path):
    c = _checker({"paths": {}})
    c.gets, c.post_reads, c.bodies, c.writers, c.templates = [], [], {}, set(), {}
    body = {"operationName": "Products", "variables": {}}
    key = f"POST /api/go/graphql {json.dumps(body, sort_keys=True)}"
    c.web_reads = [(key, "/api/go/graphql", body)]
    c.bag = lambda _t, row: dict(row)
    assert c.endpoints("ride_products", {"id": 39}) == [key] and c.bodies[key] == ("/api/go/graphql", body)
    c.writers.add(key)  # once seen writing, never used again
    assert c.endpoints("ride_products", {"id": 39}) == []


def test_money_text_round_trips_and_drifts():
    from world_driver.values import format_money_text, parse_money_text

    amount, fmt = parse_money_text("$20.94")
    assert amount == 20.94 and format_money_text(21.6, fmt) == "$21.60"
    assert format_money_text(1296.2, parse_money_text("$1,234.50")[1]) == "$1,296.20"
    assert parse_money_text("Chopped Cheese") is None and parse_money_text(20.94) is None


def test_a_process_switch_is_kept_in_overrides(tmp_path, monkeypatch):
    import yaml

    from world_driver import world as world_mod

    path = tmp_path / "world.yaml"
    path.write_text("clone: x\ngenerated:\n  processes: []\n" + world_mod.OVERRIDES_TEMPLATE)
    monkeypatch.setattr(world_mod, "world_path", lambda _e: path)
    monkeypatch.setattr(world_mod, "validate", lambda _p: None)
    world_mod.set_process_override(None, "drift:fares.fare", {"enabled": True})
    raw = yaml.safe_load(path.read_text())
    assert raw["overrides"]["processes"]["drift:fares.fare"] == {"enabled": True}
    assert raw["generated"] == {"processes": []}  # the generated part is untouched


def test_the_proxy_keeps_example_writes_with_secrets_blanked(tmp_path):
    from world_driver.proxy import path_shape, redact, remember_write

    assert path_shape("/api/rider/trips/f7612b6e21244265b443f4e5ff60f4a5/cancel") == "/api/rider/trips/{id}/cancel"
    assert redact({"password": "hunter2", "card": {"cardNumber": "4242"}, "name": "A"}) == \
        {"password": "***", "card": {"cardNumber": "***"}, "name": "A"}
    rec = tmp_path / "web_writes.json"
    for n in range(3):
        remember_write(rec, "POST", "/api/rider/trips/ongoing", {"productName": "UberX", "n": n}, 200)
    remember_write(rec, "POST", "/api/_p/api/rateOrderV1", {"store_rating": 5}, 200)
    saved = json.loads(rec.read_text())
    trips = [x for x in saved if x["shape"] == "/api/rider/trips/ongoing"]
    assert [x["body"]["n"] for x in trips] == [1, 2]  # the newest 2 per endpoint
    assert any(x["path"] == "/api/_p/api/rateOrderV1" for x in saved)


def test_the_drafter_gets_the_relevant_website_writes_first(tmp_path, monkeypatch):
    from pathlib import Path

    from world_driver import oracles

    class E:  # a minimal clone entry
        dir = tmp_path

    (tmp_path / "web_writes.json").write_text(json.dumps([
        {"method": "POST", "path": "/api/_p/api/rateOrderV1", "shape": "/api/_p/api/rateOrderV1", "body": {"x": 1},
         "status": 200, "seen": "2026-12-03T10:00:00"},
        {"method": "POST", "path": "/api/rider/trips/ongoing", "shape": "/api/rider/trips/ongoing",
         "body": {"phaseDurationsMs": {"DISPATCHING": 8000}}, "status": 200, "seen": "2026-12-03T09:00:00"}]))
    out = oracles.website_writes(E(), [("POST", "/api/rider/trips/ongoing")], {"tables": ["trips"]})
    assert out[0]["path"] == "/api/rider/trips/ongoing" and out[0]["body"]["phaseDurationsMs"] == {"DISPATCHING": 8000}
    assert Path(tmp_path / "web_writes.json").exists()
