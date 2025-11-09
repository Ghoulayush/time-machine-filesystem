import asyncio
from pathlib import Path
from typing import Optional

from . import CommandError, FileNotFoundError

async def show_diff(path: Path, version_a: Optional[str], version_b: Optional[str], unified: bool):
    if not path.exists():
        raise FileNotFoundError(path)

    version_a = version_a or "current"
    version_b = version_b or "previous"

    print(f"Comparing {version_a} vs {version_b} for {path}")

    if unified:
        await show_unified_diff(version_a, version_b)
    else:
        await show_simple_diff(version_a, version_b)

async def show_unified_diff(version_a: str, version_b: str):
    print("--- Unified Diff Format ---")
    print(f"--- file.txt\t{version_a}")
    print(f"+++ file.txt\t{version_b}")
    print("@@ -1,5 +1,6 @@")
    print("-This is the old content")
    print("-Another old line")
    print("+This is the new content")
    print("+A new line added")
    print("+Another new line")
    print(" Common line 1")
    print(" Common line 2")
    await asyncio.sleep(0)

async def show_simple_diff(version_a: str, version_b: str):
    print("--- Simple Diff Format ---")
    print(f"Differences between {version_a} and {version_b}:")
    print(f"\nRemoved lines (only in {version_a}):")
    print("  - This line was removed")
    print("  - Another removed line")
    print(f"\nAdded lines (only in {version_b}):")
    print("  + This line was added")
    print("  + Another added line")
    print("\nCommon lines:")
    print("  Common content line 1")
    print("  Common content line 2")
    await asyncio.sleep(0)