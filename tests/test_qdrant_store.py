from dxkuma_agent.memory.vectors import QdrantStore


def test_qdrant_store_passes_api_key() -> None:
    store = QdrantStore(
        "http://localhost:6333",
        episodic="episodic",
        checkpoint="checkpoint",
        dim=4,
        key="secret",
    )
    assert store._client._init_options["api_key"] == "secret"
