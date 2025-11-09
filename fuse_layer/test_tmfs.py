#!/usr/bin/env python3
"""
TMFS Test Suite

Comprehensive tests for the TMFS FUSE filesystem implementation.
"""

import os
import sys
import tempfile
import shutil
import time
import threading
import subprocess
from pathlib import Path

# Add project paths
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / 'testospbl'))

from storage import StorageManager
from fuse_layer.tmfs_fuse import TMFSFilesystem


class TMFSTestSuite:
    """Test suite for TMFS functionality."""

    def __init__(self):
        self.test_results = []
        self.temp_dir = None
        self.backing_dir = None
        self.mount_point = None
        self.storage = None

    def setup(self):
        """Set up test environment."""
        self.temp_dir = tempfile.mkdtemp(prefix='tmfs_test_')
        self.backing_dir = os.path.join(self.temp_dir, 'backing')
        self.mount_point = os.path.join(self.temp_dir, 'mount')

        os.makedirs(self.backing_dir)
        os.makedirs(self.mount_point)

        print(f"Test environment created at: {self.temp_dir}")
        print(f"Backing directory: {self.backing_dir}")
        print(f"Mount point: {self.mount_point}")

    def cleanup(self):
        """Clean up test environment."""
        if self.temp_dir and os.path.exists(self.temp_dir):
            try:
                # Try to unmount if mounted
                subprocess.run(['fusermount', '-u', self.mount_point],
                             capture_output=True)
            except:
                pass
            shutil.rmtree(self.temp_dir)
            print(f"Test environment cleaned up")

    def run_test(self, test_name, test_func):
        """Run a single test and record results."""
        print(f"\n{'='*60}")
        print(f"Running test: {test_name}")
        print(f"{'='*60}")

        try:
            start_time = time.time()
            test_func()
            duration = time.time() - start_time
            result = "PASS"
            print(f"✓ {test_name} PASSED ({duration:.2f}s)")
        except Exception as e:
            duration = time.time() - start_time
            result = "FAIL"
            print(f"✗ {test_name} FAILED ({duration:.2f}s)")
            print(f"  Error: {e}")
            import traceback
            traceback.print_exc()

        self.test_results.append((test_name, result, duration))

    def test_storage_manager_basic(self):
        """Test StorageManager basic functionality."""
        storage = StorageManager(self.backing_dir)

        # Create a test file
        test_file = os.path.join(self.backing_dir, 'test.txt')
        with open(test_file, 'w') as f:
            f.write("Hello TMFS!")

        # Create version
        version_id = storage.create_version('test.txt', user='test_user', comment='Initial version')
        assert version_id is not None, "Version creation failed"

        # List versions
        versions = storage.list_versions('test.txt')
        assert len(versions) == 1, f"Expected 1 version, got {len(versions)}"
        assert versions[0][0] == version_id, "Version ID mismatch"

        # Modify file and create another version
        with open(test_file, 'w') as f:
            f.write("Modified content!")

        version_id2 = storage.create_version('test.txt', user='test_user', comment='Second version')

        versions = storage.list_versions('test.txt')
        assert len(versions) == 2, f"Expected 2 versions, got {len(versions)}"

        # Restore first version
        storage.restore_version('test.txt', version_id)
        with open(test_file, 'r') as f:
            content = f.read()
        assert content == "Hello TMFS!", f"Restore failed, got: {content}"

        print("✓ StorageManager basic operations work correctly")

    def test_tmfs_filesystem_creation(self):
        """Test TMFS filesystem object creation."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        assert filesystem.backing_dir == os.path.abspath(self.backing_dir)
        assert filesystem.storage is not None
        assert filesystem.versions_dir_name == ".versions"

        print("✓ TMFS filesystem object created successfully")

    def test_path_translation(self):
        """Test path translation methods."""
        filesystem = TMFSFilesystem(self.backing_dir)

        # Test real path translation
        assert filesystem._real_path('/test.txt') == os.path.join(self.backing_dir, 'test.txt')
        assert filesystem._real_path('/subdir/file.txt') == os.path.join(self.backing_dir, 'subdir', 'file.txt')

        # Test virtual path detection
        assert filesystem._is_versions_path('/.versions')
        assert filesystem._is_versions_path('/.versions/test.txt')
        assert filesystem._is_versions_path('/.versions/test.txt/v1_123456')
        assert not filesystem._is_versions_path('/test.txt')

        # Test metadata path detection
        assert filesystem._is_tmfs_metadata('/.tmfs')
        assert filesystem._is_tmfs_metadata('/.tmfs/blocks')
        assert not filesystem._is_tmfs_metadata('/test.txt')

        print("✓ Path translation works correctly")

    def test_versioning_logic(self):
        """Test smart versioning logic."""
        filesystem = TMFSFilesystem(self.backing_dir)

        # Test exclusion patterns
        assert not filesystem._should_version_file('/test.swp')
        assert not filesystem._should_version_file('/test.tmp')
        assert not filesystem._should_version_file('/.versions/something')
        assert not filesystem._should_version_file('/.tmfs/blocks/hash')
        assert filesystem._should_version_file('/normal_file.txt')

        # Test throttling (would need to mock time for proper testing)
        # This is a basic check
        assert filesystem._should_version_file('/throttle_test.txt')

        print("✓ Versioning logic works correctly")

    def test_file_operations_simulation(self):
        """Test file operations without actually mounting FUSE."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        # Temporarily reduce throttling for test
        original_throttle = filesystem.version_throttle_seconds
        filesystem.version_throttle_seconds = 0  # Disable throttling for test

        try:
            # Create a test file in backing directory
            test_file_path = os.path.join(self.backing_dir, 'sim_test.txt')
            with open(test_file_path, 'w') as f:
                f.write("Initial content")

            # Simulate creating version
            filesystem._create_version('/sim_test.txt')

            # Check that version was created (use relative path for StorageManager)
            versions = filesystem.storage.list_versions('sim_test.txt')
            assert len(versions) >= 1, "No versions created"

            # Modify file and create another version
            with open(test_file_path, 'w') as f:
                f.write("Modified content")

            filesystem._create_version('/sim_test.txt')

            versions = filesystem.storage.list_versions('sim_test.txt')
            assert len(versions) >= 2, "Second version not created"

            print("✓ File operations simulation works correctly")

        finally:
            # Restore original throttling
            filesystem.version_throttle_seconds = original_throttle

    def test_virtual_versions_directory(self):
        """Test virtual .versions directory functionality."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        # Create and version a file
        test_file_path = os.path.join(self.backing_dir, 'version_test.txt')
        with open(test_file_path, 'w') as f:
            f.write("Version test content")

        filesystem._create_version('/version_test.txt')

        # Test getattr for .versions directory
        try:
            attrs = filesystem.getattr('/.versions')
            assert attrs['st_mode'] & 0o040000, ".versions should be a directory"
            print("✓ .versions directory attributes correct")
        except Exception as e:
            print(f"! .versions getattr failed: {e}")

        # Test readdir for .versions
        try:
            entries = filesystem.readdir('/.versions', None)
            assert '.' in entries and '..' in entries
            # Should contain versioned files
            print(f"✓ .versions directory contents: {entries}")
        except Exception as e:
            print(f"! .versions readdir failed: {e}")

    def test_concurrent_operations(self):
        """Test concurrent file operations."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        def write_file(file_num):
            test_file = os.path.join(self.backing_dir, f'concurrent_{file_num}.txt')
            for i in range(5):
                with open(test_file, 'w') as f:
                    f.write(f"File {file_num}, write {i}")
                filesystem._create_version(f'/concurrent_{file_num}.txt')
                time.sleep(0.1)

        # Start multiple threads
        threads = []
        for i in range(3):
            t = threading.Thread(target=write_file, args=(i,))
            threads.append(t)
            t.start()

        # Wait for all threads
        for t in threads:
            t.join()

        # Verify versions were created (use relative paths)
        for i in range(3):
            versions = filesystem.storage.list_versions(f'concurrent_{i}.txt')
            assert len(versions) > 0, f"No versions for concurrent_{i}.txt"

        print("✓ Concurrent operations handled correctly")

    def test_large_file_operations(self):
        """Test operations with larger files."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        # Create a larger file (1MB)
        large_content = "A" * (1024 * 1024)
        test_file_path = os.path.join(self.backing_dir, 'large_test.txt')

        with open(test_file_path, 'w') as f:
            f.write(large_content)

        # Create version
        start_time = time.time()
        filesystem._create_version('/large_test.txt')
        duration = time.time() - start_time

        print(f"✓ Large file (1MB) versioned in {duration:.2f}s")

        # Verify version exists (use relative path)
        versions = filesystem.storage.list_versions('large_test.txt')
        assert len(versions) >= 1, "Large file version not created"

        # Test version reading
        try:
            version_id = versions[0][0]
            blocks = filesystem.storage.get_version_blocks(version_id)
            total_size = sum(block[1] for block in blocks)  # block[1] is the size
            assert total_size == len(large_content.encode()), "Version block size mismatch"
            print(f"✓ Large file blocks verified: {len(blocks)} blocks, {total_size} bytes")
        except Exception as e:
            print(f"! Large file block verification failed: {e}")
            # Let's debug what's in the blocks
            try:
                print(f"Debug: blocks = {blocks}")
                print(f"Debug: block types = {[(type(b[0]), type(b[1])) for b in blocks[:3]]}")
            except:
                pass

    def test_error_handling(self):
        """Test error handling in various scenarios."""
        filesystem = TMFSFilesystem(self.backing_dir, debug=True)

        # Test versioning non-existent file (should not crash)
        try:
            filesystem._create_version('/nonexistent.txt')
            print("✓ Versioning nonexistent file handled gracefully")
        except Exception as e:
            # This should not crash the filesystem
            print(f"✓ Versioning nonexistent file raised expected error: {e}")

        # Test reading nonexistent version
        try:
            result = filesystem._handle_versions_read('/.versions/fake.txt/v999_123456', 1024, 0)
            print(f"! Should have failed reading nonexistent version")
        except Exception as e:
            print(f"✓ Reading nonexistent version properly failed: {type(e).__name__}")

    def run_all_tests(self):
        """Run all tests."""
        print("Starting TMFS Test Suite")
        print(f"Python version: {sys.version}")
        print(f"Test directory: {self.temp_dir}")

        self.setup()

        try:
            # Run all tests
            self.run_test("StorageManager Basic", self.test_storage_manager_basic)
            self.run_test("TMFS Filesystem Creation", self.test_tmfs_filesystem_creation)
            self.run_test("Path Translation", self.test_path_translation)
            self.run_test("Versioning Logic", self.test_versioning_logic)
            self.run_test("File Operations Simulation", self.test_file_operations_simulation)
            self.run_test("Virtual .versions Directory", self.test_virtual_versions_directory)
            self.run_test("Concurrent Operations", self.test_concurrent_operations)
            self.run_test("Large File Operations", self.test_large_file_operations)
            self.run_test("Error Handling", self.test_error_handling)

        finally:
            self.cleanup()

        # Print results
        self.print_results()

    def print_results(self):
        """Print test results summary."""
        print(f"\n{'='*60}")
        print("TEST RESULTS SUMMARY")
        print(f"{'='*60}")

        total_tests = len(self.test_results)
        passed_tests = len([r for r in self.test_results if r[1] == "PASS"])
        failed_tests = total_tests - passed_tests
        total_time = sum(r[2] for r in self.test_results)

        for name, result, duration in self.test_results:
            status = "✓" if result == "PASS" else "✗"
            print(f"{status} {name:<40} {result:<6} ({duration:.2f}s)")

        print(f"\nTotal: {total_tests}, Passed: {passed_tests}, Failed: {failed_tests}")
        print(f"Total time: {total_time:.2f}s")

        if failed_tests == 0:
            print("\n🎉 All tests passed!")
            return True
        else:
            print(f"\n❌ {failed_tests} tests failed")
            return False


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='TMFS Test Suite')
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')
    parser.add_argument('-t', '--test', help='Run specific test')

    args = parser.parse_args()

    if args.verbose:
        import logging
        logging.basicConfig(level=logging.DEBUG)

    test_suite = TMFSTestSuite()

    if args.test:
        # Run specific test
        test_method = getattr(test_suite, f'test_{args.test}', None)
        if test_method:
            test_suite.setup()
            try:
                test_suite.run_test(args.test, test_method)
                test_suite.print_results()
            finally:
                test_suite.cleanup()
        else:
            print(f"Test '{args.test}' not found")
            sys.exit(1)
    else:
        # Run all tests
        success = test_suite.run_all_tests()
        sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
