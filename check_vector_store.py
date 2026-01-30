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

# Check vector store status
vector_count = vector_store.get_count()
print(f"Vector store documents: {vector_count}")

# Check database
recent_changes = db.get_changes(limit=10)
print(f"\nDatabase recent changes: {len(recent_changes)}")

print("\nMost recent changes in database:")
for change in recent_changes[:5]:
    print(f"  {change.timestamp} | {change.category} | {change.component} | {change.change_type}")

# Check if Node.js uninstall is in vector store
print("\n\nSearching vector store for 'Node.js uninstalled'...")
results = vector_store.search(
    query="Node.js uninstalled removed software",
    top_k=10
)

print(f"\nVector store results for Node.js uninstall query:")
if results:
    for i, result in enumerate(results):
        print(f"\n{i+1}. Distance: {result.get('distance', 'N/A'):.3f}")
        print(f"   Component: {result.get('component', 'N/A')}")
        print(f"   Type: {result.get('change_type', 'N/A')}")
        print(f"   Timestamp: {result.get('timestamp', 'N/A')}")
        print(f"   Category: {result.get('category', 'N/A')}")
else:
    print("No results found!")

# Check for specific Node.js uninstall event
print("\n\nChecking if today's Node.js uninstall event is indexed...")
all_data = vector_store._collection.get()
node_uninstall_found = False

if all_data['metadatas']:
    for meta in all_data['metadatas']:
        if (meta.get('component') == 'MsiInstaller' and 
            meta.get('change_type') == 'uninstalled' and
            'Node.js' in str(meta.get('details', ''))):
            print(f"✓ Found: {meta.get('timestamp')} - {meta.get('component')} - {meta.get('change_type')}")
            node_uninstall_found = True

if not node_uninstall_found:
    print("✗ Node.js uninstall event NOT found in vector store!")
    print("\nThis explains why the AI didn't mention it.")
    print("The background indexing might be delayed or not running.")
