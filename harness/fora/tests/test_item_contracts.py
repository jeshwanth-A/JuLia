from __future__ import annotations

from pathlib import Path

from system import (
    ItemRecord,
    ProvenanceMetadata,
    RUNTIME_CONTRACT_VOCABULARY_V1,
    RUNTIME_SCHEMA_NAMES_V1,
)
from system.storage.context_store import ContextStore


def test_item_record_contract_serializes_with_schema_and_vocabulary() -> None:
    item = ItemRecord(
        item_id="item_demo",
        kind="response",
        title="Draft answer",
        content="Working answer",
        media_type="text/plain",
        data_ref="items/item_demo.txt",
        tags=["draft", "response"],
        related_vision_ids=["vision_alpha"],
        related_tool_ids=["planner"],
        session_id="session_demo",
        promoted_to_vision_id="vision_promoted",
        provenance=ProvenanceMetadata(created_by="tests", source="session"),
    ).to_dict()

    assert item["schema"] == RUNTIME_SCHEMA_NAMES_V1["item_record"]
    assert item["item_id"] == "item_demo"
    assert item["kind"] == "response"
    assert item["session_id"] == "session_demo"
    assert item["promoted_to_vision_id"] == "vision_promoted"
    assert item["provenance"]["created_by"] == "tests"
    assert "session-scoped" in RUNTIME_CONTRACT_VOCABULARY_V1["item"]


def test_context_store_item_crud_and_promotion_roundtrip(tmp_path: Path) -> None:
    store = ContextStore(root=tmp_path)
    item = store.create_item(
        kind="plan_draft",
        title="Initial draft",
        content="# Phase 1 draft",
        media_type="text/markdown",
        tags=["draft", "phase1"],
        related_tool_ids=["planner"],
        session_id="session-1",
    )

    loaded = store.get_item(item.item_id)
    assert loaded is not None
    assert loaded.kind == "plan_draft"
    assert loaded.tags == ["draft", "phase1"]
    assert [row.item_id for row in store.list_items(session_id="session-1")] == [item.item_id]

    updated = store.update_item(
        item.item_id,
        title="Updated draft",
        tags=["phase1", "updated"],
        related_vision_ids=["vision_seed"],
        related_tool_ids="planner",
    )
    assert updated is not None
    assert updated.title == "Updated draft"
    assert updated.tags == ["phase1", "updated"]
    assert updated.related_vision_ids == ["vision_seed"]
    assert updated.related_tool_ids == ["planner"]

    promoted = store.promote_item_to_vision(item.item_id, title="Promoted draft")
    assert promoted.kind == "plan_draft"
    assert promoted.title == "Promoted draft"
    assert store.get_item(item.item_id) is not None
    assert store.get_item(item.item_id).promoted_to_vision_id == promoted.vision_id

    promoted_path = tmp_path / Path(promoted.location)
    assert promoted_path.exists()
    assert promoted_path.read_text(encoding="utf-8") == "# Phase 1 draft"

    promoted_again = store.promote_item_to_vision(item.item_id)
    assert promoted_again.vision_id == promoted.vision_id

    reloaded = ContextStore(root=tmp_path)
    reloaded_item = reloaded.get_item(item.item_id)
    reloaded_vision = reloaded.get_vision_record(promoted.vision_id)
    assert reloaded_item is not None
    assert reloaded_item.title == "Updated draft"
    assert reloaded_item.promoted_to_vision_id == promoted.vision_id
    assert reloaded_vision is not None
    assert reloaded_vision.title == "Promoted draft"


def test_items_do_not_appear_in_vision_listings_and_can_be_deleted(
    tmp_path: Path,
) -> None:
    store = ContextStore(root=tmp_path)
    reference = store.create_vision(
        kind="image",
        title="Reference",
        source="upload",
        location="visions/reference.png",
    )
    item = store.create_item(
        kind="sub_result",
        title="Scratch result",
        content="Not durable yet",
        session_id="session-2",
    )

    vision_ids = [record.vision_id for record in store.list_vision_records()]
    assert vision_ids == [reference.id]
    assert store.get_visions()[0].id == reference.id
    assert item.item_id not in vision_ids

    assert store.delete_item(item.item_id) is True
    assert store.get_item(item.item_id) is None

    reloaded = ContextStore(root=tmp_path)
    assert reloaded.list_items() == []
    assert [record.vision_id for record in reloaded.list_vision_records()] == [
        reference.id
    ]
