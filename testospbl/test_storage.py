# test_storage.py
import os
import shutil
import tempfile
from storage import StorageManager

def write_file(path, data: bytes):
    with open(path, "wb") as f:
        f.write(data)

def read_file(path):
    with open(path, "rb") as f:
        return f.read()

def main():
    tmpdir = tempfile.mkdtemp(prefix="tmfs_test_")
    print("Using tmp backing dir:", tmpdir)
    sm = StorageManager(tmpdir)
    file_rel = "docs/report.txt"
    full = os.path.join(tmpdir, file_rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)

    # v1
    write_file(full, b"version one\n")
    v1 = sm.create_version(file_rel)
    print("Created version:", v1)

    # v2
    write_file(full, b"version two\nmore\n")
    v2 = sm.create_version(file_rel)
    print("Created version:", v2)

    # list
    print("Versions:", sm.list_versions(file_rel))

    # restore v1
    sm.restore_version(file_rel, v1)
    data = read_file(full)
    print("Restored content (should be v1):", data)

    # delete v1
    sm.delete_version(v1)
    print("Deleted version", v1)

    # garbage collect
    sm.garbage_collect()
    print("Ran GC")
    sm.close()

    #cleanup
    shutil.rmtree(tmpdir)
    print("Test finished and cleaned up")

if __name__ == "__main__":
    main()
