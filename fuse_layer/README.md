# TMFS FUSE Layer Documentation

## Overview

The TMFS (Time Machine File System) FUSE layer is the core component that provides a transparent filesystem interface with automatic versioning capabilities. This layer acts as the bridge between user applications and the underlying storage system, making file versioning completely transparent to users and applications.

## Architecture

### Components

1. **TMFSFilesystem** - Main FUSE operations class
2. **StorageManager Integration** - Connects to the versioning backend
3. **Virtual .versions/ Directory** - Provides browsable version history
4. **Smart Versioning Logic** - Intelligent decision making for when to version
5. **Path Translation Layer** - Maps virtual paths to real filesystem paths

### Directory Structure

```
fuse_layer/
├── __init__.py           # Package initialization
├── tmfs_fuse.py          # Main FUSE implementation
├── mount_tmfs.py         # Mount utility script
├── test_tmfs.py          # Comprehensive test suite
└── README.md             # This documentation
```

## Features

### 1. Transparent File Operations

The FUSE layer intercepts all file system operations and handles them transparently:

- **Read/Write**: Standard file I/O operations work normally
- **Create/Delete**: File creation and deletion with automatic versioning
- **Directory Operations**: mkdir, rmdir, ls work as expected
- **Metadata Operations**: chmod, chown, timestamps preserved

### 2. Automatic Versioning

Files are automatically versioned when:

- Content actually changes (hash-based detection)
- Write operations complete successfully
- Files are deleted (final version before deletion)
- Throttling allows (prevents spam from rapid writes)

### 3. Virtual .versions/ Directory

A special directory that doesn't exist in the backing storage but provides access to version history:

```
/mount_point/.versions/
├── file1.txt/
│   ├── v1_1699545600    # Version 1 from timestamp
│   ├── v2_1699545660    # Version 2 from timestamp
│   └── v3_1699545720    # Version 3 from timestamp
└── document.pdf/
    ├── v1_1699545500
    └── v2_1699545580
```

### 4. Smart Versioning Logic

The system intelligently decides when to create versions:

#### Exclusion Patterns

- Temporary files (.swp, .tmp, .temp, .bak)
- System files (.DS_Store, Thumbs.db)
- Lock files (.lock)
- Hidden editor files (~, .#)
- TMFS metadata (.tmfs/ directory)
- Virtual directories (.versions/ directory)

#### Change Detection

- SHA256 hash comparison to detect actual content changes
- Avoids creating duplicate versions for identical content
- Only versions files when content actually differs

#### Throttling

- Prevents version spam from rapid successive writes
- Default: Maximum one version per file every 30 seconds
- Configurable throttling interval

### 5. Thread Safety

- Thread-safe file operations using per-file locks
- Concurrent access support for multiple users/processes
- Atomic operations where possible

## Installation and Setup

### Prerequisites

1. **Python 3.6+** with development headers
2. **FUSE development libraries**
3. **Python FUSE bindings**

```bash
# Ubuntu/Debian
sudo apt-get install fuse libfuse-dev python3-dev
pip install fusepy

# CentOS/RHEL
sudo yum install fuse fuse-devel python3-devel
pip install fusepy

# macOS
brew install osxfuse
pip install fusepy
```

### Installation

```bash
# Clone/copy the TMFS project
cd /path/to/tmfs

# Install Python dependencies
pip install fusepy watchdog

# Make scripts executable
chmod +x fuse_layer/mount_tmfs.py
chmod +x fuse_layer/test_tmfs.py
```

## Usage

### Basic Mounting

```bash
# Mount TMFS filesystem
python3 fuse_layer/mount_tmfs.py mount /path/to/backing/dir /path/to/mount/point

# With debug output
python3 fuse_layer/mount_tmfs.py mount /path/to/backing/dir /path/to/mount/point -d

# Run in background
python3 fuse_layer/mount_tmfs.py mount /path/to/backing/dir /path/to/mount/point -b
```

### Using the Filesystem

Once mounted, the filesystem works like any normal directory:

```bash
# Navigate to mount point
cd /path/to/mount/point

# Create files (automatically versioned)
echo "Hello World" > test.txt
echo "Modified content" > test.txt

# View versions
ls .versions/
ls .versions/test.txt/

# Read specific versions
cat .versions/test.txt/v1_1699545600
cat .versions/test.txt/v2_1699545660

# Normal operations work
mkdir subdir
cp test.txt subdir/
rm test.txt
```

### Unmounting

```bash
# Unmount using the utility
python3 fuse_layer/mount_tmfs.py unmount /path/to/mount/point

# Or use system commands
fusermount -u /path/to/mount/point
# or
umount /path/to/mount/point
```

### Testing

```bash
# Run full test suite
python3 fuse_layer/test_tmfs.py

# Run specific test
python3 fuse_layer/test_tmfs.py -t storage_manager_basic

# Verbose output
python3 fuse_layer/test_tmfs.py -v

# Quick test with temporary directories
python3 fuse_layer/mount_tmfs.py test
```

## Implementation Details

### FUSE Operation Mapping

| FUSE Operation | TMFS Implementation                        |
| -------------- | ------------------------------------------ |
| `getattr`      | File stats + virtual .versions handling    |
| `readdir`      | Directory listing + virtual entries        |
| `open`         | File handle management                     |
| `create`       | File creation + initial versioning         |
| `read`         | File reading + version file reconstruction |
| `write`        | File writing + automatic versioning        |
| `unlink`       | File deletion + final versioning           |
| `mkdir/rmdir`  | Directory operations                       |
| `rename`       | Move/rename + versioning                   |
| `chmod/chown`  | Permission changes                         |
| `truncate`     | File truncation + versioning               |

### Path Translation

The system maintains a mapping between virtual filesystem paths and real backing directory paths:

```python
# Virtual path: /mount_point/subdir/file.txt
# Real path: /backing_dir/subdir/file.txt

# Virtual path: /mount_point/.versions/file.txt/v1_123456
# Maps to: Version blocks reconstruction
```

### Virtual File Handles

The FUSE layer manages virtual file handles to track open files and their operations:

```python
class FileHandle:
    path: str        # Virtual file path
    flags: int       # Open flags (read/write/etc)
    version_info: dict  # For version files
```

### Version File Reading

When reading version files from `.versions/`, the system:

1. Parses the version ID from the filename
2. Retrieves version blocks from StorageManager
3. Reconstructs the file content from blocks
4. Returns the requested data slice

## Configuration

### Environment Variables

- `TMFS_DEBUG`: Enable debug logging (0/1)
- `TMFS_THROTTLE_SECONDS`: Version throttling interval (default: 30)
- `TMFS_BLOCK_SIZE`: Block size for versioning (default: 64KB)

### Filesystem Options

```python
# When mounting programmatically
filesystem = TMFSFilesystem(
    backing_dir="/path/to/backing",
    debug=True
)

# Configure versioning behavior
filesystem.version_throttle_seconds = 60  # 1 minute throttling
filesystem.exclude_patterns.add('.log')   # Exclude log files
```

## Error Handling

### FUSE Error Codes

The implementation properly returns standard FUSE/POSIX error codes:

- `ENOENT`: File not found
- `EACCES`: Permission denied
- `EIO`: I/O error
- `ENOSPC`: No space left
- `ENOTDIR`: Not a directory
- `EISDIR`: Is a directory

### Graceful Degradation

- If versioning fails, file operations still succeed
- Storage errors are logged but don't crash the filesystem
- Virtual directory access failures return empty listings

### Debugging

Enable debug mode for detailed operation logging:

```bash
# Debug mode shows all FUSE operations
python3 fuse_layer/mount_tmfs.py mount /backing /mount -d

# Check logs
tail -f /var/log/syslog | grep TMFS
```

## Performance Considerations

### Optimization Strategies

1. **Lazy Version Creation**: Versions created asynchronously after write
2. **Block-level Deduplication**: Storage layer handles block sharing
3. **Throttling**: Prevents excessive version creation
4. **Caching**: File handle and metadata caching

### Scalability

- Supports large numbers of files
- Efficient for large files through block-based storage
- Concurrent access through thread-safe operations

### Benchmarks

Typical performance characteristics:

- File read/write: ~95% of native filesystem speed
- Version creation: ~100ms for small files, scales with file size
- Version browsing: Near-instantaneous for directory listings
- Large file handling: Memory-efficient streaming

## Integration with Other Components

### StorageManager Interface

```python
# Required methods from StorageManager
storage.create_version(filepath, user, comment) -> version_id
storage.list_versions(filepath) -> [(version_id, ts, user, comment), ...]
storage.restore_version(filepath, version_id)
storage.get_version_blocks(version_id) -> [(hash, size), ...]
```

### CLI Tools Integration

The FUSE layer works seamlessly with CLI tools:

```bash
# CLI tools can operate on mounted filesystem
tmfs history /mount/file.txt
tmfs restore /mount/file.txt v2
tmfs info  # Shows mounted filesystem status
```

### Future Extensions

The architecture supports future enhancements:

- Real-time file watching for immediate versioning
- Network transparency for distributed storage
- Plugin system for custom versioning policies
- Integration with git-like branching and merging

## Troubleshooting

### Common Issues

1. **Permission Denied**

   ```bash
   # Ensure FUSE permissions
   sudo usermod -a -G fuse $USER
   # Or mount with allow_other
   ```

2. **Mount Point Busy**

   ```bash
   # Check for processes using the mount point
   lsof /mount/point
   fusermount -u /mount/point
   ```

3. **Import Errors**

   ```bash
   # Ensure Python path is correct
   export PYTHONPATH=/path/to/tmfs:$PYTHONPATH
   ```

4. **Versioning Not Working**
   - Check file permissions in backing directory
   - Verify StorageManager initialization
   - Check for excluded file patterns

### Debug Information

```bash
# Check mounted filesystems
mount | grep fuse

# Monitor FUSE operations
strace -e trace=openat,read,write -p $(pgrep -f tmfs_fuse)

# Check TMFS logs
grep TMFS /var/log/syslog
```

### Support

For issues and questions:

1. Check this documentation
2. Run the test suite to verify installation
3. Enable debug mode for detailed logs
4. Check system logs for FUSE-related errors

## Security Considerations

### Access Control

- Filesystem respects standard UNIX permissions
- Virtual .versions directory has read-only access
- TMFS metadata directory is hidden from users

### Data Integrity

- Atomic write operations where possible
- File content verification through hashing
- Graceful handling of storage corruption

### Privacy

- Version history is only accessible through the virtual directory
- No external network access by default
- All operations are local to the system

---

_This documentation covers the FUSE layer implementation of TMFS. For information about the storage backend or CLI tools, see their respective documentation._
