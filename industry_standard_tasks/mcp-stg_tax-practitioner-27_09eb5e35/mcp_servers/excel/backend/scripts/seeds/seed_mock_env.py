"""Seed mock RL environment data."""

from app.models import DummyRlEnvMockTable
from scripts.seeds.seed_utils import generate_snapshot_id


def seed_mock_env(db):
    """Seed the DummyRlEnvMockTable with sample snapshot data."""
    
    print("  → Seeding Mock Environment Snapshots...")
    
    # Create sample snapshots
    sample_snapshots = [
        {
            "snapshot_id": generate_snapshot_id(),
            "payload": '{"state": {"example": "data", "timestamp": "2024-01-01T00:00:00Z"}}',
        },
        {
            "snapshot_id": generate_snapshot_id(),
            "payload": '{"state": {"example": "data2", "timestamp": "2024-01-02T00:00:00Z"}}',
        },
        {
            "snapshot_id": generate_snapshot_id(),
            "payload": '{"state": {"example": "data3", "timestamp": "2024-01-03T00:00:00Z"}}',
        },
    ]
    
    created_count = 0
    for snapshot_data in sample_snapshots:
        snapshot = DummyRlEnvMockTable(
            snapshot_id=snapshot_data["snapshot_id"],
            payload=snapshot_data["payload"],
        )
        db.add(snapshot)
        created_count += 1
    
    db.flush()
    print(f"    ✓ Created {created_count} mock environment snapshots")

