import sqlite3

# Connect to database
conn = sqlite3.connect('data/system_changes.db')
cursor = conn.cursor()

# Search for Node.js related changes
query = """
SELECT timestamp, category, component, change_type, details, severity 
FROM changes 
WHERE details LIKE '%node%' OR details LIKE '%Node%' OR component LIKE '%node%'
ORDER BY timestamp DESC 
LIMIT 50
"""

cursor.execute(query)
rows = cursor.fetchall()

print(f"Found {len(rows)} Node.js related changes:")
print("=" * 100)

if rows:
    for row in rows:
        timestamp, category, component, change_type, details, severity = row
        print(f"Time: {timestamp}")
        print(f"Category: {category}")
        print(f"Component: {component}")
        print(f"Type: {change_type}")
        print(f"Details: {details}")
        print(f"Severity: {severity}")
        print("-" * 100)
else:
    print("No Node.js related events found in the database.")
    print("\nChecking all recent changes (last 10):")
    cursor.execute("SELECT timestamp, category, component, change_type FROM changes ORDER BY timestamp DESC LIMIT 10")
    recent = cursor.fetchall()
    for r in recent:
        print(f"  {r[0]} | {r[1]} | {r[2]} | {r[3]}")

conn.close()
