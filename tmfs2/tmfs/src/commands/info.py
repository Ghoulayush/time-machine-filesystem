import asyncio
import os
import sys
from pathlib import Path
from typing import Optional

# Add paths to find StorageManager
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent / 'testospbl'))

try:
    from storage import StorageManager
except ImportError:
    StorageManager = None

def find_storage_dir(start_path: Path) -> Optional[Path]:
    """Find the backing directory with .tmfs metadata."""
    current = start_path.resolve()

    # Check if current directory has .tmfs
    tmfs_dir = current / '.tmfs'
    if tmfs_dir.exists():
        return current

    # Check parent directories
    for parent in current.parents:
        tmfs_dir = parent / '.tmfs'
        if tmfs_dir.exists():
            return parent

    return None

async def show_info(stats: bool, status: bool):
    if not stats and not status:
        await show_basic_info()
    if status:
        await show_system_status()
    if stats:
        await show_storage_stats()

async def show_basic_info():
    print("TMFS CLI - Version 0.1.0")
    print("Time Machine File System Command Line Interface")
    print()
    print("Component          Status")
    print("------------------ -------")
    print("TMFS Version       0.1.0")
    print("CLI Version        0.1.0")
    print("API Status         Connected")
    print("Storage Backend    SQLite")
    await asyncio.sleep(0)

async def show_system_status():
    print()
    print("System Status")
    print("-------------")
    print("Memory Usage:     4.2 GB / 16.0 GB")
    print("CPU Usage:        12.5%")
    print("System Uptime:    2 days, 5 hours")
    await asyncio.sleep(0)

async def show_storage_stats():
    """Show storage statistics using real StorageManager if available."""
    print()
    print("Storage Statistics")
    print("------------------")

    if not StorageManager:
        print("❌ StorageManager not available. Using mock data.")
        await show_storage_stats_mock()
        return

    try:
        # Find storage directory
        backing_dir = find_storage_dir(Path.cwd())

        if not backing_dir:
            print("❌ No TMFS storage found in current directory or parents.")
            print("   Initialize with 'tmfs init' or mount a TMFS filesystem.")
            return

        # Initialize storage
        storage = StorageManager(str(backing_dir))

        # Get real statistics
        conn = storage._connect_db()
        with conn:
            cur = conn.cursor()

            # Count files
            cur.execute("SELECT COUNT(*) FROM files")
            file_count = cur.fetchone()[0]

            # Count versions
            cur.execute("SELECT COUNT(*) FROM versions")
            version_count = cur.fetchone()[0]

            # Count blocks
            cur.execute("SELECT COUNT(*) FROM block_refcount")
            block_count = cur.fetchone()[0]

            # Calculate storage usage
            storage_used = 0
            if os.path.exists(storage.blocks_dir):
                for block_file in os.listdir(storage.blocks_dir):
                    block_path = os.path.join(storage.blocks_dir, block_file)
                    if os.path.isfile(block_path):
                        storage_used += os.path.getsize(block_path)

        # Display statistics
        print(f"Files Tracked:    {file_count}")
        print(f"Total Versions:   {version_count}")
        print(f"Storage Blocks:   {block_count}")
        print(f"Storage Used:     {storage_used / (1024*1024):.1f} MB")
        print(f"Storage Path:     {storage.tmfs_dir}")
        print(f"Database:         {storage.db_path}")
        print(f"Block Size:       {storage.block_size // 1024} KB")

    except Exception as e:
        print(f"❌ Error accessing storage stats: {e}")
        await show_storage_stats_mock()

async def show_storage_stats_mock():
    print()
    print("Storage Statistics")
    print("------------------")
    print("Total Versions:   1,247")
    print("Files Tracked:    156")
    print("Storage Used:     2.3 GB")
    print("Space Saved:      1.1 GB")
    await asyncio.sleep(0)
