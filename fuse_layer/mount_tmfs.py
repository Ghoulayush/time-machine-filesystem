#!/usr/bin/env python3
"""
TMFS Mount Utility

This script provides an easy way to mount and manage TMFS filesystems.
"""

import os
import sys
import signal
import subprocess
import argparse
import time
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / 'testospbl'))

from fuse_layer.tmfs_fuse import TMFSFilesystem
from fuse import FUSE


def check_dependencies():
    """Check if FUSE is available on the system."""
    try:
        import fuse
        return True
    except ImportError:
        return False


def check_mount_point(mount_point):
    """Check if mount point is valid and empty."""
    if not os.path.exists(mount_point):
        print(f"Error: Mount point {mount_point} does not exist")
        return False

    if not os.path.isdir(mount_point):
        print(f"Error: {mount_point} is not a directory")
        return False

    if os.listdir(mount_point):
        print(f"Warning: Mount point {mount_point} is not empty")
        response = input("Continue anyway? [y/N]: ")
        if response.lower() != 'y':
            return False

    return True


def create_test_environment(backing_dir):
    """Create a test environment with sample files."""
    backing_path = Path(backing_dir)
    backing_path.mkdir(exist_ok=True)

    # Create sample files
    (backing_path / "test.txt").write_text("Hello TMFS!\nThis is a test file.\n")
    (backing_path / "readme.md").write_text("# TMFS Test Directory\n\nThis is for testing TMFS.\n")

    # Create subdirectory
    subdir = backing_path / "subdir"
    subdir.mkdir(exist_ok=True)
    (subdir / "nested.txt").write_text("Nested file content\n")

    print(f"Created test environment in {backing_dir}")


def mount_tmfs(backing_dir, mount_point, debug=False, foreground=True):
    """Mount TMFS filesystem."""
    if not check_dependencies():
        print("Error: FUSE Python bindings not available. Install with: pip install fusepy")
        return False

    if not os.path.exists(backing_dir):
        print(f"Backing directory {backing_dir} does not exist.")
        response = input("Create it? [y/N]: ")
        if response.lower() == 'y':
            os.makedirs(backing_dir, exist_ok=True)
            create_test_environment(backing_dir)
        else:
            return False

    if not check_mount_point(mount_point):
        return False

    print(f"\nMounting TMFS...")
    print(f"  Backing directory: {os.path.abspath(backing_dir)}")
    print(f"  Mount point: {os.path.abspath(mount_point)}")
    print(f"  Debug mode: {debug}")
    print()

    try:
        filesystem = TMFSFilesystem(backing_dir, debug=debug)

        def signal_handler(signum, frame):
            print("\nReceived signal, unmounting...")
            sys.exit(0)

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        print("Filesystem mounted! Press Ctrl+C to unmount.")
        print(f"Try: ls {mount_point}")
        print(f"Try: echo 'Hello!' > {mount_point}/hello.txt")
        print(f"Try: ls {mount_point}/.versions/")
        print()

        FUSE(filesystem, mount_point,
             foreground=foreground,
             allow_other=False,  # Change to True if you want other users to access
             debug=debug)

    except Exception as e:
        print(f"Error mounting filesystem: {e}")
        if debug:
            import traceback
            traceback.print_exc()
        return False

    return True


def unmount(mount_point):
    """Unmount TMFS filesystem."""
    try:
        subprocess.run(['fusermount', '-u', mount_point], check=True)
        print(f"Unmounted {mount_point}")
        return True
    except subprocess.CalledProcessError:
        try:
            subprocess.run(['umount', mount_point], check=True)
            print(f"Unmounted {mount_point}")
            return True
        except subprocess.CalledProcessError as e:
            print(f"Failed to unmount {mount_point}: {e}")
            return False


def list_versions(backing_dir, filename):
    """List versions of a file using StorageManager directly."""
    sys.path.insert(0, str(Path(__file__).parent.parent / 'testospbl'))
    from storage import StorageManager

    try:
        storage = StorageManager(backing_dir)
        versions = storage.list_versions(filename)

        if not versions:
            print(f"No versions found for {filename}")
            return

        print(f"Versions for {filename}:")
        for version_id, created_ts, user, comment in versions:
            timestamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(created_ts))
            print(f"  v{version_id}: {timestamp} by {user}")
            if comment:
                print(f"    Comment: {comment}")

    except Exception as e:
        print(f"Error listing versions: {e}")


def main():
    parser = argparse.ArgumentParser(description='TMFS Mount Utility')
    parser.add_argument('command', choices=['mount', 'unmount', 'versions', 'test'],
                       help='Command to execute')
    parser.add_argument('backing_dir', nargs='?', help='Backing directory')
    parser.add_argument('mount_point', nargs='?', help='Mount point')
    parser.add_argument('-d', '--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('-b', '--background', action='store_true', help='Run in background')
    parser.add_argument('-f', '--filename', help='Filename for versions command')

    args = parser.parse_args()

    if args.command == 'mount':
        if not args.backing_dir or not args.mount_point:
            print("Error: mount command requires backing_dir and mount_point")
            sys.exit(1)
        success = mount_tmfs(args.backing_dir, args.mount_point,
                           debug=args.debug, foreground=not args.background)
        sys.exit(0 if success else 1)

    elif args.command == 'unmount':
        if not args.mount_point:
            print("Error: unmount command requires mount_point")
            sys.exit(1)
        success = unmount(args.mount_point)
        sys.exit(0 if success else 1)

    elif args.command == 'versions':
        if not args.backing_dir or not args.filename:
            print("Error: versions command requires backing_dir and --filename")
            sys.exit(1)
        list_versions(args.backing_dir, args.filename)

    elif args.command == 'test':
        # Quick test mode
        backing_dir = args.backing_dir or '/tmp/tmfs_test_backing'
        mount_point = args.mount_point or '/tmp/tmfs_test_mount'

        # Create directories if they don't exist
        os.makedirs(backing_dir, exist_ok=True)
        os.makedirs(mount_point, exist_ok=True)

        print("Running TMFS test...")
        create_test_environment(backing_dir)
        success = mount_tmfs(backing_dir, mount_point, debug=args.debug)
        sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
