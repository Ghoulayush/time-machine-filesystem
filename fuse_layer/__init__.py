"""
TMFS (Time Machine File System) FUSE Layer

This module implements the FUSE filesystem layer that provides:
1. Transparent file system operations
2. Automatic versioning integration with StorageManager
3. Virtual .versions/ directory for browsing versions
4. Smart versioning logic with change detection and exclusion patterns
"""

from .tmfs_fuse import TMFSFilesystem

__version__ = "1.0.0"
__all__ = ["TMFSFilesystem"]
