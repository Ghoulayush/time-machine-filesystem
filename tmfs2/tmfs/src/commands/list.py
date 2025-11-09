import asyncio
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

# Add paths to find StorageManager
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent / 'testospbl'))

from . import CommandError, FileNotFoundError

try:
    from storage import StorageManager
except ImportError:
    StorageManager = None

@dataclass
class FileVersion:
    version_id: str
    timestamp: datetime
    size: int
    checksum: str
    operation: str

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

async def list_versions(path: Path, detailed: bool, limit: Optional[int]):
    """List versions of a file using real StorageManager if available."""

    if not StorageManager:
        print("❌ StorageManager not available. Using mock data.")
        return await list_versions_mock(path, detailed, limit)

    # Convert absolute path to relative path for storage
    try:
        # Try to find the storage backing directory
        backing_dir = find_storage_dir(path.parent if path.is_file() else path)

        if not backing_dir:
            # Try current working directory
            backing_dir = find_storage_dir(Path.cwd())

        if not backing_dir:
            print(f"❌ No TMFS storage found. Initialize with 'tmfs init' or mount a TMFS filesystem.")
            return

        # Initialize storage
        storage = StorageManager(str(backing_dir))

        # Convert path to relative path
        if path.is_absolute():
            try:
                rel_path = path.relative_to(backing_dir)
            except ValueError:
                rel_path = Path(path.name)
        else:
            rel_path = path

        # Get versions from real storage
        versions_data = storage.list_versions(str(rel_path))

        if not versions_data:
            print(f"No versions found for {path}")
            return

        print(f"Found {len(versions_data)} versions for {path}")
        print()

        if detailed:
            print("Version | Timestamp           | User      | Comment")
            print("-" * 65)

            for version_id, created_ts, user, comment in versions_data[:limit] if limit else versions_data:
                timestamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(created_ts))
                user_short = user[:8] if user else 'unknown'
                comment_short = comment[:30] + "..." if comment and len(comment) > 30 else comment or ""
                print(f"v{version_id:<6} | {timestamp} | {user_short:<8} | {comment_short}")
        else:
            print("Version | Timestamp           | User")
            print("-" * 40)

            for version_id, created_ts, user, comment in versions_data[:limit] if limit else versions_data:
                timestamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(created_ts))
                user_short = user[:8] if user else 'unknown'
                print(f"v{version_id:<6} | {timestamp} | {user_short}")

    except Exception as e:
        print(f"❌ Error accessing versions: {e}")
        print("Falling back to mock data...")
        await list_versions_mock(path, detailed, limit)

async def list_versions_mock(path: Path, detailed: bool, limit: Optional[int]):
    """Original mock implementation for fallback."""
    if not path.exists():
        raise FileNotFoundError(path)

    versions = await get_versions()

    if not versions:
        print(f"No versions found for {path}")
        return

    display_versions_table(versions, detailed, limit)

async def get_versions() -> List[FileVersion]:
    now = datetime.now()
    versions = [
        FileVersion(
            version_id="v1",
            timestamp=now - timedelta(hours=2),
            size=1024,
            checksum="a1b2c3d4",
            operation="CREATE",
        ),
        FileVersion(
            version_id="v2",
            timestamp=now - timedelta(hours=1),
            size=2048,
            checksum="b2c3d4e5",
            operation="MODIFY",
        ),
        FileVersion(
            version_id="v3",
            timestamp=now,
            size=1536,
            checksum="c3d4e5f6",
            operation="MODIFY",
        ),
    ]
    return versions

def display_versions_table(versions: List[FileVersion], detailed: bool, limit: Optional[int]):
    display_versions = versions[:limit] if limit else versions

    if detailed:
        print("{:<8} {:<20} {:<10} {:<8} {}".format("Version", "Timestamp", "Size", "Op", "Checksum"))
        print("-" * 60)
        for version in display_versions:
            print("{:<8} {:<20} {:<10} {:<8} {}".format(
                version.version_id,
                version.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                format_size(version.size),
                version.operation,
                version.checksum
            ))
    else:
        print("{:<8} {:<20} {:<10} {}".format("Version", "Timestamp", "Size", "Operation"))
        print("-" * 50)
        for version in display_versions:
            print("{:<8} {:<20} {:<10} {}".format(
                version.version_id,
                version.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                format_size(version.size),
                version.operation
            ))

def format_size(size: int) -> str:
    KB = 1024
    MB = KB * 1024
    if size >= MB:
        return f"{size / MB:.1f} MB"
    elif size >= KB:
        return f"{size / KB:.1f} KB"
    else:
        return f"{size} B"
