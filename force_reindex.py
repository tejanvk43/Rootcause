"""Force a full re-index of the vector store from the database."""

import sys
from src.storage.vector_store import LocalVectorStore
from src.storage.database import Database
from src.ai.embeddings import LocalEmbedder
from src.utils.config import Config

# Initialize components
config = Config()
db = Database(config.database_path)
embedder = LocalEmbedder()
vector_store = LocalVectorStore(
    persist_directory=config.vector_db_path,
    embedding_function=embedder.get_chromadb_embedding_function()
)

print("Starting re-index...")
print(f"Database: {db.get_stats()['total_changes']} total changes")
print(f"Vector store: {vector_store.get_count()} documents before re-index")

# Get unindexed changes
unindexed = db.get_unindexed_changes(limit=1000)
print(f"\nFound {len(unindexed)} unindexed changes")

if unindexed:
    # Check for Node.js uninstall
    node_uninstall = [c for c in unindexed if 'Node.js' in str(c.details) and c.change_type == 'uninstalled']
    if node_uninstall:
        print(f"\n✓ Found Node.js uninstall event in unindexed queue:")
        for c in node_uninstall:
            print(f"  {c.timestamp} | {c.component} | {c.change_type}")
    
    # Index them
    print(f"\nIndexing {len(unindexed)} changes...")
    ids = vector_store.add_changes(unindexed)
    print(f"✓ Indexed {len(ids)} changes")
    
    # Mark as indexed in database
    change_ids = [c.details.get('id') for c in unindexed if c.details.get('id')]
    if change_ids:
        db.mark_indexed(change_ids)
        print(f"✓ Marked {len(change_ids)} changes as indexed")
    
    print(f"\nVector store: {vector_store.get_count()} documents after re-index")
    
    # Now search for Node.js uninstall
    print("\n\nSearching for Node.js uninstall...")
    results = vector_store.search(
        query="Node.js uninstalled removed software package",
        top_k=5
    )
    
    for i, result in enumerate(results, 1):
        print(f"\n{i}. Distance: {result.get('distance', 'N/A'):.3f}")
        print(f"   Timestamp: {result.get('timestamp', 'N/A')}")
        print(f"   Component: {result.get('component', 'N/A')}")
        print(f"   Type: {result.get('change_type', 'N/A')}")
        print(f"   Category: {result.get('category', 'N/A')}")
else:
    print("\nAll changes are already indexed!")

print("\n\n✅ Re-index complete!")
print("The AI chat interface should now show the Node.js uninstall event.")
