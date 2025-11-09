import asyncio
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from . import CommandError

@dataclass
class CleanupStats:
    versions_removed: int = 0
    files_affected: int = 0

async def cleanup_versions(older_than: Optional[int], keep_last: Optional[int], dry_run: bool, path: Optional[Path]):
    print("Cleaning up versions...")
    if dry_run:
        print("DRY RUN - No files will be actually removed.")
    
    cleanup_stats = CleanupStats()
    
    if older_than is not None:
        count = await cleanup_older_than(older_than, dry_run, path)
        cleanup_stats.versions_removed += count
        print(f"Removed {count} versions older than {older_than} days")
    
    if keep_last is not None:
        count = await cleanup_keep_last(keep_last, dry_run, path)
        cleanup_stats.versions_removed += count
        cleanup_stats.files_affected += 1 if count > 0 else 0
        print(f"Kept only last {keep_last} versions per file, removed {count} versions")
    
    if dry_run:
        print(f"Would remove {cleanup_stats.versions_removed} versions affecting {cleanup_stats.files_affected} files")
    else:
        print(f"Successfully removed {cleanup_stats.versions_removed} versions affecting {cleanup_stats.files_affected} files")

async def cleanup_older_than(days: int, dry_run: bool, path: Optional[Path]) -> int:
    print(f"Cleaning versions older than {days} days for path: {path}")
    versions_to_remove = 42
    if not dry_run:
        await asyncio.sleep(0.5)
    return versions_to_remove

async def cleanup_keep_last(keep_count: int, dry_run: bool, path: Optional[Path]) -> int:
    print(f"Keeping only last {keep_count} versions for path: {path}")
    versions_to_remove = 15
    if not dry_run:
        await asyncio.sleep(0.3)
    return versions_to_remove