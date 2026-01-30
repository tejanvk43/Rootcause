"""Verify Node.js uninstall event is now indexed."""

from src.storage.vector_store import LocalVectorStore
from src.storage.database import Database
from src.ai.embeddings import LocalEmbedder
from src.utils.config import Config

# Initialize
config = Config()
db = Database(config.database_path)
embedder = LocalEmbedder()
vector_store = LocalVectorStore(
    persist_directory=config.vector_db_path,
    embedding_function=embedder.get_chromadb_embedding_function()
)

print("Testing Node.js uninstall detection...")
print(f"Vector store: {vector_store.get_count()} documents\n")

# Search with AI query
results = vector_store.search(
    query="What software was recently uninstalled? Show me Node.js removal",
    top_k=5
)

print("Search results:")
for i, result in enumerate(results, 1):
    metadata = result.get('metadata', {})
    print(f"\n{i}. Similarity: {result.get('similarity', 0):.2%} (distance: {result.get('distance', 0):.3f})")
    print(f"   Timestamp: {metadata.get('timestamp', 'N/A')}")
    print(f"   Component: {metadata.get('component', 'N/A')}")
    print(f"   Type: {metadata.get('change_type', 'N/A')}")
    print(f"   Category: {metadata.get('category', 'N/A')}")
    
    # Show document text (truncated)
    doc = result.get('document', '')
    if doc:
        print(f"   Text: {doc[:150]}...")

# Check for Node.js specifically
node_found = False
for result in results:
    metadata = result.get('metadata', {})
    doc = result.get('document', '').lower()
    if 'node' in doc and 'uninstall' in metadata.get('change_type', ''):
        node_found = True
        print("\n✅ SUCCESS: Node.js uninstall event is NOW indexed and searchable!")
        break

if not node_found:
    print("\n⚠️ Node.js uninstall not in top 5 results. Checking database...")
    # Check if it was marked as indexed
    import sqlite3
    conn = sqlite3.connect(str(config.database_path))
    cursor = conn.execute("""
        SELECT id, timestamp, indexed 
        FROM changes 
        WHERE details LIKE '%Node.js%' AND change_type = 'uninstalled'
        ORDER BY timestamp DESC 
        LIMIT 1
    """)
    row = cursor.fetchone()
    if row:
        print(f"  Found in DB: ID={row[0]}, timestamp={row[1]}, indexed={row[2]}")
        if row[2] == 1:
            print("  ✓ Marked as indexed in database")
        else:
            print("  ✗ NOT marked as indexed in database - this is the problem!")
    conn.close()
