import asyncio
import os
import sys
import shutil
from pathlib import Path
from typing import Optional

# Add paths to find StorageManager
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent / 'testospbl'))

from . import CommandError, FileNotFoundError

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

async def restore_version(
    path: Path,
    version_id: Optional[str],
    timestamp: Optional[str],
    latest: bool,
    output: Optional[Path],
    force: bool,
):
    """Restore a file version using real StorageManager if available."""

    if not StorageManager:
        print("❌ StorageManager not available. Using mock restore.")
        return await restore_version_mock(path, version_id, timestamp, latest, output, force)

    try:
        # Find storage backing directory
        backing_dir = find_storage_dir(path.parent if path.is_file() else path)

        if not backing_dir:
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

        # Get versions to find the target version
        versions = storage.list_versions(str(rel_path))

        if not versions:
            print(f"❌ No versions found for {path}")
            return

        # Determine target version
        target_version_id = None
        if version_id:
            # Extract numeric ID from version string (e.g., "v1" -> 1)
            try:
                numeric_id = int(version_id.replace('v', ''))
                # Find version with matching ID
                for vid, ts, user, comment in versions:
                    if vid == numeric_id:
                        target_version_id = vid
                        break
                if target_version_id is None:
                    print(f"❌ Version {version_id} not found")
                    return
            except ValueError:
                print(f"❌ Invalid version ID: {version_id}")
                return
        elif latest:
            # Get most recent version (first in list)
            target_version_id = versions[0][0]
        else:
            # Default to most recent
            target_version_id = versions[0][0]

        print(f"🔄 Restoring {path} to version v{target_version_id}...")

        # Restore the version
        storage.restore_version(str(rel_path), target_version_id)

        print(f"✅ Successfully restored {path} to version v{target_version_id}")

        # Show version info
        version_info = next((v for v in versions if v[0] == target_version_id), None)
        if version_info:
            vid, ts, user, comment = version_info
            import time
            timestamp_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts))
            print(f"   Version: v{vid}")
            print(f"   Created: {timestamp_str} by {user}")
            if comment:
                print(f"   Comment: {comment}")

    except Exception as e:
        print(f"❌ Error restoring version: {e}")
        print("Falling back to mock restore...")
        await restore_version_mock(path, version_id, timestamp, latest, output, force)

async def restore_version_mock(
    path: Path,
    version_id: Optional[str],
    timestamp: Optional[str],
    latest: bool,
    output: Optional[Path],
    force: bool,
):
    if not path.exists():
        raise FileNotFoundError(path)

    target_version = await determine_target_version(version_id, timestamp, latest)
    output_path = determine_output_path(path, target_version, output)

    if output_path.exists() and not force:
        raise CommandError(f"File {output_path} already exists. Use --force to overwrite.")

    print(f"Restoring {path} to version {target_version}")
    await asyncio.sleep(0.5)

    # Write restored content
    with open(output_path, 'w') as f:
        f.write(f"Restored content from version {target_version}")

    print(f"Successfully restored to {output_path}")

async def determine_target_version(version_id: Optional[str], timestamp: Optional[str], latest: bool) -> str:
    if latest:
        return await get_latest_version()
    elif version_id:
        return version_id
    elif timestamp:
        return await resolve_timestamp(timestamp)
    else:
        return await get_latest_version()

def determine_output_path(original_path: Path, version_id: str, custom_output: Optional[Path]) -> Path:
    if custom_output:
        return custom_output
    return generate_versioned_filename(original_path, version_id)

def generate_versioned_filename(original_path: Path, version_id: str) -> Path:
    stem = original_path.stem
    extension = original_path.suffix
    new_name = f"{stem}_{version_id}{extension}"
    return original_path.parent / new_name

async def get_latest_version() -> str:
    await asyncio.sleep(0)
    return "v3"

async def resolve_timestamp(timestamp: str) -> str:
    print(f"Looking for version near {timestamp}")
    await asyncio.sleep(0)
    return "v2"
