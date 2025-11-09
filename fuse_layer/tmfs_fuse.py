"""
TMFS FUSE Filesystem Implementation

This module implements the core FUSE operations for TMFS:
- Mount/unmount functionality
- Basic file operations (read, write, create, delete)
- Directory operations
- Automatic versioning integration
- Virtual .versions/ directory
- Smart versioning logic
"""

import os
import sys
import time
import stat
import errno
import hashlib
import logging
import threading
from typing import Dict, List, Optional, Union
from collections import defaultdict

from fuse import FUSE, FuseOSError, Operations, LoggingMixIn

# Add parent directories to path to import StorageManager
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'testospbl'))
from storage import StorageManager


class TMFSFilesystem(LoggingMixIn, Operations):
    """
    Time Machine File System FUSE implementation.

    Provides a transparent filesystem with automatic versioning and
    virtual version browsing capabilities.
    """

    def __init__(self, backing_dir: str, debug: bool = False):
        """
        Initialize TMFS filesystem.

        Args:
            backing_dir: Directory where actual files are stored
            debug: Enable debug logging
        """
        self.backing_dir = os.path.abspath(backing_dir)
        self.versions_dir_name = ".versions"
        self.tmfs_dir_name = ".tmfs"

        # Initialize logging
        self._setup_logging(debug)

        # Initialize storage manager
        try:
            self.storage = StorageManager(self.backing_dir)
            self.logger.info("StorageManager initialized successfully")
        except Exception as e:
            self.logger.error("Failed to initialize StorageManager: %s", e)
            raise

        # File operation tracking for smart versioning
        self.file_locks = defaultdict(threading.Lock)
        self.last_version_time = {}  # Track when files were last versioned
        self.version_throttle_seconds = 30  # Don't version same file within 30s

        # Exclusion patterns for versioning
        self.exclude_patterns = {
            '.swp', '.tmp', '.temp', '.bak', '.lock',
            '.DS_Store', 'Thumbs.db', '~', '.#'
        }

        # Virtual file handle tracking
        self._file_handles = {}
        self._next_fh = 1000
        self._fh_lock = threading.Lock()

        self.logger.info("TMFS filesystem initialized for backing_dir: %s", self.backing_dir)

    def _setup_logging(self, debug: bool):
        """Setup logging configuration."""
        self.logger = logging.getLogger('tmfs.fuse')
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter('[TMFS-FUSE] %(levelname)s: %(message)s')
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

        self.logger.setLevel(logging.DEBUG if debug else logging.INFO)

    def _get_file_handle(self, path: str, flags: int) -> int:
        """Generate and track a file handle."""
        with self._fh_lock:
            fh = self._next_fh
            self._next_fh += 1
            self._file_handles[fh] = {'path': path, 'flags': flags}
            return fh

    def _release_file_handle(self, fh: int):
        """Release a file handle."""
        with self._fh_lock:
            self._file_handles.pop(fh, None)

    def _real_path(self, path: str) -> str:
        """
        Convert FUSE path to real filesystem path.

        Args:
            path: Virtual filesystem path

        Returns:
            Real filesystem path in backing directory
        """
        if path.startswith('/'):
            path = path[1:]
        return os.path.join(self.backing_dir, path)

    def _is_versions_path(self, path: str) -> bool:
        """Check if path is in virtual .versions/ directory."""
        path_parts = path.strip('/').split('/')
        return len(path_parts) > 0 and path_parts[0] == self.versions_dir_name

    def _is_tmfs_metadata(self, path: str) -> bool:
        """Check if path is TMFS metadata directory."""
        path_parts = path.strip('/').split('/')
        return len(path_parts) > 0 and path_parts[0] == self.tmfs_dir_name

    def _should_version_file(self, path: str) -> bool:
        """
        Determine if a file should be versioned based on smart logic.

        Args:
            path: File path to check

        Returns:
            True if file should be versioned
        """
        # Don't version virtual paths
        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            return False

        # Get filename
        filename = os.path.basename(path)

        # Check exclude patterns
        for pattern in self.exclude_patterns:
            if filename.endswith(pattern) or pattern in filename:
                return False

        # Check throttling
        current_time = time.time()
        last_time = self.last_version_time.get(path, 0)
        if current_time - last_time < self.version_throttle_seconds:
            self.logger.debug("Skipping version for %s - throttled", path)
            return False

        return True

    def _file_content_changed(self, path: str) -> bool:
        """
        Check if file content actually changed by comparing hashes.

        Args:
            path: File path to check (virtual path starting with /)

        Returns:
            True if content changed or this is first version
        """
        try:
            real_path = self._real_path(path)
            if not os.path.exists(real_path):
                return False

            # Get current file hash
            with open(real_path, 'rb') as f:
                current_hash = hashlib.sha256(f.read()).hexdigest()

            # Convert to relative path for StorageManager
            relative_path = path.lstrip('/')

            # Get last version hash (if any)
            versions = self.storage.list_versions(relative_path)
            if not versions:
                return True  # First version

            # Compare with most recent version
            last_version_id = versions[0][0]  # Most recent is first
            try:
                blocks = self.storage.get_version_blocks(last_version_id)
                if blocks:
                    # For simplicity, we'll just check if number of blocks changed
                    # A more sophisticated approach would reconstruct and hash
                    return True  # Always version for now
            except Exception as e:
                self.logger.debug("Error comparing versions: %s", e)
                return True

        except Exception as e:
            self.logger.debug("Error checking file change: %s", e)
            return True  # Default to versioning on error

        return True

    def _create_version(self, path: str):
        """
        Create a version of the file using StorageManager.

        Args:
            path: File path to version (virtual path starting with /)
        """
        if not self._should_version_file(path):
            return

        if not self._file_content_changed(path):
            self.logger.debug("File %s content unchanged, skipping version", path)
            return

        try:
            real_path = self._real_path(path)
            if not os.path.exists(real_path):
                return

            # Convert virtual path to relative path for StorageManager
            # Remove leading slash to make it relative
            relative_path = path.lstrip('/')
            if not relative_path:
                return  # Don't version root directory

            # Create version through storage manager
            version_id = self.storage.create_version(
                relative_path,
                user=os.getlogin() if hasattr(os, 'getlogin') else 'unknown',
                comment=f"Automatic version from filesystem write"
            )

            # Update throttling timestamp
            self.last_version_time[path] = time.time()

            self.logger.info("Created version %d for file: %s", version_id, path)

        except Exception as e:
            # Don't crash filesystem if versioning fails
            self.logger.error("Failed to create version for %s: %s", path, e)

    # FUSE Operation Implementation

    def getattr(self, path, fh=None):
        """Get file attributes."""
        self.logger.debug("getattr: %s", path)

        # Handle virtual .versions directory
        if path == '/' + self.versions_dir_name:
            st = {
                'st_mode': stat.S_IFDIR | 0o755,
                'st_nlink': 2,
                'st_size': 4096,
                'st_ctime': time.time(),
                'st_mtime': time.time(),
                'st_atime': time.time(),
                'st_uid': os.getuid(),
                'st_gid': os.getgid(),
            }
            return st

        # Handle virtual version paths
        if self._is_versions_path(path):
            return self._handle_versions_getattr(path)

        # Hide .tmfs metadata directory
        if self._is_tmfs_metadata(path):
            raise FuseOSError(errno.ENOENT)

        # Handle real files
        real_path = self._real_path(path)
        try:
            st = os.lstat(real_path)
            return {
                'st_mode': st.st_mode,
                'st_nlink': st.st_nlink,
                'st_size': st.st_size,
                'st_ctime': st.st_ctime,
                'st_mtime': st.st_mtime,
                'st_atime': st.st_atime,
                'st_uid': st.st_uid,
                'st_gid': st.st_gid,
            }
        except OSError:
            raise FuseOSError(errno.ENOENT)

    def readdir(self, path, fh):
        """Read directory contents."""
        self.logger.debug("readdir: %s", path)

        # Handle virtual .versions directory
        if path == '/' + self.versions_dir_name:
            return self._handle_versions_readdir()

        # Handle virtual version subdirectories
        if self._is_versions_path(path):
            return self._handle_versions_file_readdir(path)

        # Handle real directory
        real_path = self._real_path(path)
        try:
            entries = ['.', '..']
            for name in os.listdir(real_path):
                # Hide .tmfs metadata
                if name != self.tmfs_dir_name:
                    entries.append(name)

            # Add virtual .versions directory to root
            if path == '/':
                entries.append(self.versions_dir_name)

            return entries
        except OSError:
            raise FuseOSError(errno.ENOENT)

    def _handle_versions_getattr(self, path: str):
        """Handle getattr for virtual version paths."""
        path_parts = path.strip('/').split('/')[1:]  # Remove .versions

        if len(path_parts) == 0:
            # .versions/ directory itself
            st = {
                'st_mode': stat.S_IFDIR | 0o755,
                'st_nlink': 2,
                'st_size': 4096,
                'st_ctime': time.time(),
                'st_mtime': time.time(),
                'st_atime': time.time(),
                'st_uid': os.getuid(),
                'st_gid': os.getgid(),
            }
            return st

        elif len(path_parts) == 1:
            # .versions/filename/ directory
            filename = path_parts[0]

            # Check if this file has versions
            try:
                versions = self.storage.list_versions(filename)
                if versions:
                    st = {
                        'st_mode': stat.S_IFDIR | 0o755,
                        'st_nlink': 2,
                        'st_size': 4096,
                        'st_ctime': time.time(),
                        'st_mtime': time.time(),
                        'st_atime': time.time(),
                        'st_uid': os.getuid(),
                        'st_gid': os.getgid(),
                    }
                    return st
            except Exception:
                pass

        elif len(path_parts) == 2:
            # .versions/filename/version_file
            filename = path_parts[0]
            version_filename = path_parts[1]

            # Parse version from filename (format: v{id}_{timestamp})
            try:
                if version_filename.startswith('v') and '_' in version_filename:
                    version_id = int(version_filename.split('_')[0][1:])

                    versions = self.storage.list_versions(filename)
                    version_data = next((v for v in versions if v[0] == version_id), None)

                    if version_data:
                        # Try to get file size from version blocks
                        blocks = self.storage.get_version_blocks(version_id)
                        total_size = sum(block[1] for block in blocks) if blocks else 0

                        st = {
                            'st_mode': stat.S_IFREG | 0o644,
                            'st_nlink': 1,
                            'st_size': total_size,
                            'st_ctime': version_data[1],  # created_ts
                            'st_mtime': version_data[1],
                            'st_atime': time.time(),
                            'st_uid': os.getuid(),
                            'st_gid': os.getgid(),
                        }
                        return st
            except Exception as e:
                self.logger.debug("Error handling version file getattr: %s", e)

        raise FuseOSError(errno.ENOENT)

    def _handle_versions_readdir(self):
        """Handle readdir for .versions/ directory."""
        entries = ['.', '..']

        try:
            # Get all files that have versions
            # We need to scan the storage to find versioned files
            conn = self.storage._connect_db()
            with conn:
                cur = conn.cursor()
                cur.execute("SELECT DISTINCT f.path FROM files f JOIN versions v ON f.file_id = v.file_id")
                rows = cur.fetchall()

            for row in rows:
                file_path = row[0]
                # Convert path to just filename for display
                filename = os.path.basename(file_path) if '/' in file_path else file_path
                if filename and filename not in entries:
                    entries.append(filename)

        except Exception as e:
            self.logger.error("Error reading versions directory: %s", e)

        return entries

    def _handle_versions_file_readdir(self, path: str):
        """Handle readdir for .versions/filename/ directory."""
        path_parts = path.strip('/').split('/')[1:]  # Remove .versions
        if len(path_parts) != 1:
            raise FuseOSError(errno.ENOENT)

        filename = path_parts[0]

        entries = ['.', '..']

        try:
            versions = self.storage.list_versions(filename)
            for version_data in versions:
                version_id, created_ts, user, comment = version_data
                # Format: v{id}_{timestamp}
                version_filename = f"v{version_id}_{int(created_ts)}"
                entries.append(version_filename)

        except Exception as e:
            self.logger.error("Error reading versions for %s: %s", filename, e)

        return entries

    def open(self, path, flags):
        """Open a file."""
        self.logger.debug("open: %s (flags: %s)", path, flags)

        # Handle virtual version files
        if self._is_versions_path(path):
            return self._handle_versions_open(path, flags)

        # Handle real files
        real_path = self._real_path(path)

        # Check if file exists or if we're creating it
        if not os.path.exists(real_path) and (flags & os.O_CREAT):
            # This will be handled by create() callback
            pass

        try:
            # We don't actually open the file here, just return a handle
            return self._get_file_handle(path, flags)
        except OSError as e:
            raise FuseOSError(e.errno)

    def _handle_versions_open(self, path: str, flags):
        """Handle opening virtual version files."""
        if flags & (os.O_WRONLY | os.O_RDWR):
            # Don't allow writing to version files
            raise FuseOSError(errno.EACCES)

        return self._get_file_handle(path, flags)

    def create(self, path, mode):
        """Create a new file."""
        self.logger.debug("create: %s (mode: %o)", path, mode)

        # Don't allow creating files in virtual directories
        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)

        try:
            # Create the actual file
            fd = os.open(real_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
            os.close(fd)

            # Create initial version after file is created
            self._create_version(path)

            return self._get_file_handle(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)

        except OSError as e:
            raise FuseOSError(e.errno)

    def read(self, path, size, offset, fh):
        """Read file contents."""
        self.logger.debug("read: %s (size: %d, offset: %d)", path, size, offset)

        # Handle virtual version files
        if self._is_versions_path(path):
            return self._handle_versions_read(path, size, offset)

        # Handle real files
        real_path = self._real_path(path)
        try:
            with open(real_path, 'rb') as f:
                f.seek(offset)
                return f.read(size)
        except OSError as e:
            raise FuseOSError(e.errno)

    def _handle_versions_read(self, path: str, size: int, offset: int):
        """Handle reading virtual version files."""
        path_parts = path.strip('/').split('/')[1:]  # Remove .versions

        if len(path_parts) != 2:
            raise FuseOSError(errno.ENOENT)

        filename = path_parts[0]
        version_filename = path_parts[1]

        try:
            # Parse version ID from filename
            if not version_filename.startswith('v') or '_' not in version_filename:
                raise FuseOSError(errno.ENOENT)

            version_id = int(version_filename.split('_')[0][1:])

            # Get version blocks
            blocks = self.storage.get_version_blocks(version_id)
            if not blocks:
                raise FuseOSError(errno.ENOENT)

            # Reconstruct file content
            content = b''
            for block_hash, block_size in blocks:
                block_path = os.path.join(self.storage.blocks_dir, block_hash)
                if os.path.exists(block_path):
                    with open(block_path, 'rb') as bf:
                        content += bf.read()

            # Return requested portion
            return content[offset:offset+size]

        except (ValueError, IndexError, OSError) as e:
            self.logger.debug("Error reading version file: %s", e)
            raise FuseOSError(errno.ENOENT)

    def write(self, path, data, offset, fh):
        """Write file contents."""
        self.logger.debug("write: %s (size: %d, offset: %d)", path, len(data), offset)

        # Don't allow writing to virtual directories
        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)

        try:
            with self.file_locks[path]:  # Thread-safe file operations
                with open(real_path, 'r+b') as f:
                    f.seek(offset)
                    written = f.write(data)
                    f.flush()
                    os.fsync(f.fileno())

                # Create version after successful write
                self._create_version(path)

                return written

        except OSError as e:
            raise FuseOSError(e.errno)

    def truncate(self, path, length, fh=None):
        """Truncate file to specified length."""
        self.logger.debug("truncate: %s (length: %d)", path, length)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            with open(real_path, 'r+b') as f:
                f.truncate(length)
                f.flush()
                os.fsync(f.fileno())

            # Create version after truncation
            self._create_version(path)

        except OSError as e:
            raise FuseOSError(e.errno)

    def flush(self, path, fh):
        """Flush file buffers."""
        self.logger.debug("flush: %s", path)
        # Most of the flushing is handled in write/truncate
        return 0

    def release(self, path, fh):
        """Release file handle."""
        self.logger.debug("release: %s", path)
        self._release_file_handle(fh)
        return 0

    def fsync(self, path, datasync, fh):
        """Synchronize file contents."""
        self.logger.debug("fsync: %s", path)
        # File syncing is handled in write operations
        return 0

    def unlink(self, path):
        """Delete a file."""
        self.logger.debug("unlink: %s", path)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            # Create final version before deletion
            if os.path.exists(real_path):
                self._create_version(path)

            os.unlink(real_path)

            # Clean up tracking
            self.last_version_time.pop(path, None)

        except OSError as e:
            raise FuseOSError(e.errno)

    def mkdir(self, path, mode):
        """Create a directory."""
        self.logger.debug("mkdir: %s (mode: %o)", path, mode)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            os.mkdir(real_path, mode)
        except OSError as e:
            raise FuseOSError(e.errno)

    def rmdir(self, path):
        """Remove a directory."""
        self.logger.debug("rmdir: %s", path)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            os.rmdir(real_path)
        except OSError as e:
            raise FuseOSError(e.errno)

    def rename(self, old, new):
        """Rename/move a file or directory."""
        self.logger.debug("rename: %s -> %s", old, new)

        if (self._is_versions_path(old) or self._is_tmfs_metadata(old) or
            self._is_versions_path(new) or self._is_tmfs_metadata(new)):
            raise FuseOSError(errno.EACCES)

        old_real = self._real_path(old)
        new_real = self._real_path(new)

        try:
            # Create version before rename if it's a file
            if os.path.isfile(old_real):
                self._create_version(old)

            os.rename(old_real, new_real)

            # Update tracking
            if old in self.last_version_time:
                self.last_version_time[new] = self.last_version_time.pop(old)

        except OSError as e:
            raise FuseOSError(e.errno)

    def chmod(self, path, mode):
        """Change file permissions."""
        self.logger.debug("chmod: %s (mode: %o)", path, mode)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            os.chmod(real_path, mode)
        except OSError as e:
            raise FuseOSError(e.errno)

    def chown(self, path, uid, gid):
        """Change file ownership."""
        self.logger.debug("chown: %s (uid: %d, gid: %d)", path, uid, gid)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            os.chown(real_path, uid, gid)
        except OSError as e:
            raise FuseOSError(e.errno)

    def utimens(self, path, times=None):
        """Update file timestamps."""
        self.logger.debug("utimens: %s", path)

        if self._is_versions_path(path) or self._is_tmfs_metadata(path):
            raise FuseOSError(errno.EACCES)

        real_path = self._real_path(path)
        try:
            if times is None:
                os.utime(real_path)
            else:
                os.utime(real_path, times)
        except OSError as e:
            raise FuseOSError(e.errno)

    def statfs(self, path):
        """Get filesystem statistics."""
        real_path = self._real_path(path)
        try:
            stv = os.statvfs(real_path)
            return {
                'f_bavail': stv.f_bavail,
                'f_bfree': stv.f_bfree,
                'f_blocks': stv.f_blocks,
                'f_bsize': stv.f_bsize,
                'f_favail': stv.f_favail,
                'f_ffree': stv.f_ffree,
                'f_files': stv.f_files,
                'f_flag': stv.f_flag,
                'f_frsize': stv.f_frsize,
                'f_namemax': stv.f_namemax,
            }
        except OSError as e:
            raise FuseOSError(e.errno)


def main():
    """Main entry point for mounting TMFS filesystem."""
    import argparse

    parser = argparse.ArgumentParser(description='TMFS - Time Machine File System')
    parser.add_argument('backing_dir', help='Directory where files are stored')
    parser.add_argument('mount_point', help='Directory where filesystem will be mounted')
    parser.add_argument('-d', '--debug', action='store_true', help='Enable debug output')
    parser.add_argument('-f', '--foreground', action='store_true', help='Run in foreground')

    args = parser.parse_args()

    if not os.path.exists(args.backing_dir):
        print(f"Error: Backing directory {args.backing_dir} does not exist")
        sys.exit(1)

    if not os.path.exists(args.mount_point):
        print(f"Error: Mount point {args.mount_point} does not exist")
        sys.exit(1)

    print(f"Mounting TMFS...")
    print(f"  Backing directory: {args.backing_dir}")
    print(f"  Mount point: {args.mount_point}")
    print(f"  Debug mode: {args.debug}")

    try:
        filesystem = TMFSFilesystem(args.backing_dir, debug=args.debug)
        FUSE(filesystem, args.mount_point,
             foreground=args.foreground,
             allow_other=True,
             debug=args.debug)
    except Exception as e:
        print(f"Error mounting filesystem: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
