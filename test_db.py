import sys
sys.path.append('d:/Clicky')
from database.service import DatabaseService

db = DatabaseService()
print("Initializing...")
db.initialize_db()
print("Done!")
