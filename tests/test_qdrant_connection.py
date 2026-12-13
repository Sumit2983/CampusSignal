from campussignal.config import Settings
from campussignal.db.qdrant_store import QdrantStore

settings = Settings()
store = QdrantStore(settings)

print("Remote connection:", store._is_remote)

collections = store.client.get_collections()

print("Connected successfully!")
print("Collections:", collections)
print("Testing collection_exists...")
exists = store.client.collection_exists("campus_notices")
print("Collection exists:", exists)

print("Both operations completed!")