#!/usr/bin/env python3
"""
Database Reset Script
"""

import os
import sys
from app import app, db

print("🔄 Resetting Lost Person Database...")
print("="*60)

# Database file path
db_file = 'persons.db'

# Confirm reset
response = input("This will delete all data! Continue? (yes/no): ")
if response.lower() not in ['yes', 'y']:
    print("Operation cancelled.")
    sys.exit(0)

# Backup old database if exists
backup_file = None
if os.path.exists(db_file):
    import shutil
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = f"{db_file}.backup_{timestamp}"
    try:
        shutil.copy2(db_file, backup_file)
        print(f"📁 Database backed up as: {backup_file}")
    except Exception as e:
        print(f"⚠️ Could not backup database: {e}")

# Reset database
try:
    with app.app_context():
        # Drop all tables
        db.drop_all()
        # Create all tables
        db.create_all()
        print("✅ Database reset successfully!")
        
        # Verify table structure
        from sqlalchemy import inspect
        inspector = inspect(db.engine)
        
        print("\n📊 Database Schema:")
        print("-" * 40)
        tables = inspector.get_table_names()
        for table in tables:
            print(f"\nTable: {table}")
            columns = inspector.get_columns(table)
            for col in columns:
                print(f"  - {col['name']} ({col['type']})")
    
    print("\n" + "="*60)
    print("🎉 Database setup complete!")
    print("\nNext steps:")
    print("1. Run: python app.py")
    print("2. Visit: http://127.0.0.1:5000")
    print("3. Register some persons first")
    print("4. Then test image search feature")
    print("="*60)
    
except Exception as e:
    print(f"\n❌ Error: {e}")
    if backup_file and os.path.exists(backup_file):
        print("Try restoring from backup...")
        try:
            shutil.copy2(backup_file, db_file)
            print("Backup restored.")
        except:
            print("Could not restore backup.")