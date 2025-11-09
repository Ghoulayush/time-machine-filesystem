import os
import sqlite3
import hashlib
import time
import logging
from uuid import uuid4

DEFAULT_BLOCK_SIZE = 64 * 1024

logger = logging.getLogger("tmfs.storage")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


class StorageManager:
    def __init__(self, backing_dir: str, block_size: int = DEFAULT_BLOCK_SIZE):
        self.backing_dir = os.path.abspath(backing_dir)
        self.tmfs_dir = os.path.join(self.backing_dir, ".tmfs")
        self.blocks_dir = os.path.join(self.tmfs_dir, "blocks")
        self.db_path = os.path.join(self.tmfs_dir, "meta.sqlite")
        self.block_size = block_size

        os.makedirs(self.blocks_dir, exist_ok=True)
        self._init_db()
        logger.info("StorageManager ready. backing=%s", self.backing_dir)

    def _connect_db(self):
        conn = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_db(self):
        sql = """
        CREATE TABLE IF NOT EXISTS files (
            file_id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT UNIQUE NOT NULL,
            last_seen_ts INTEGER
        );
        CREATE TABLE IF NOT EXISTS versions (
            version_id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id INTEGER NOT NULL,
            created_ts INTEGER,
            user TEXT,
            comment TEXT,
            FOREIGN KEY(file_id) REFERENCES files(file_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS version_blocks (
            version_id INTEGER NOT NULL,
            position INTEGER NOT NULL,
            block_hash TEXT NOT NULL,
            block_size INTEGER NOT NULL,
            PRIMARY KEY (version_id, position),
            FOREIGN KEY(version_id) REFERENCES versions(version_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS block_refcount (
            block_hash TEXT PRIMARY KEY,
            refcount INTEGER NOT NULL
        );
        """
        conn = self._connect_db()
        with conn:
            conn.executescript(sql)
        conn.close()
        logger.debug("DB initialized at %s", self.db_path)

    # Path helpers

    def _relpath(self, filepath: str) -> str:
        """Normalize filepath to a relative path inside backing_dir."""
        if os.path.isabs(filepath):
            filepath = os.path.relpath(filepath, self.backing_dir)
        return os.path.normpath(filepath).replace("\\", "/")

    def _fullpath(self, relpath: str) -> str:
        """Convert a relative path to absolute file path inside backing_dir."""
        return os.path.join(self.backing_dir, relpath)

    def _chunk_and_write_blocks(self, fullpath: str):
        results = []
        logger.debug("Chunking file: %s", fullpath)
        with open(fullpath, "rb") as f:
            pos = 0
            while True:
                data = f.read(self.block_size)
                if not data:
                    break
                h = hashlib.sha256(data).hexdigest()
                block_path = os.path.join(self.blocks_dir, h)
                if not os.path.exists(block_path):
                    tmp_name = os.path.join(self.blocks_dir, f".tmp-{h}-{uuid4().hex}")
                    with open(tmp_name, "wb") as bf:
                        bf.write(data)
                        bf.flush()
                        try:
                            os.fsync(bf.fileno())
                        except Exception:
                            pass
                    try:
                        os.replace(tmp_name, block_path)
                    except Exception:
                        if os.path.exists(block_path):
                            try:
                                os.remove(tmp_name)
                            except Exception:
                                pass
                results.append((h, len(data)))
                pos += 1
        logger.debug("Chunking done: %d blocks", len(results))
        return results
    
    # Core API

    def create_version(self, filepath: str, user: str = None, comment: str = None):
        """
        Create a version entry for `filepath` (path relative to backing dir or absolute inside backing dir).
        Returns version_id.
        """
        relpath = self._relpath(filepath)
        fullpath = self._fullpath(relpath)
        if not os.path.exists(fullpath):
            raise FileNotFoundError(f"File not found: {fullpath}")

        hashes = self._chunk_and_write_blocks(fullpath)

        conn = self._connect_db()
        try:
            with conn:
                cur = conn.cursor()
                ts = int(time.time())
                cur.execute("INSERT OR IGNORE INTO files (path, last_seen_ts) VALUES (?, ?)", (relpath, ts))
                cur.execute("SELECT file_id FROM files WHERE path = ?", (relpath,))
                row = cur.fetchone()
                file_id = row[0]

                cur.execute("INSERT INTO versions (file_id, created_ts, user, comment) VALUES (?, ?, ?, ?)",
                            (file_id, ts, user or os.getlogin(), comment))
                version_id = cur.lastrowid

                for pos, (h, sz) in enumerate(hashes):
                    cur.execute("INSERT INTO version_blocks (version_id, position, block_hash, block_size) VALUES (?, ?, ?, ?)",
                                (version_id, pos, h, sz))

                    try:
                        cur.execute("INSERT INTO block_refcount (block_hash, refcount) VALUES (?, 1)", (h,))
                    except sqlite3.IntegrityError:
                        cur.execute("UPDATE block_refcount SET refcount = refcount + 1 WHERE block_hash = ?", (h,))
            logger.info("Created version %d for %s (%d blocks)", version_id, relpath, len(hashes))
            return version_id
        finally:
            conn.close()

    def list_versions(self, filepath: str):
        """Return a list of (version_id, created_ts, user, comment)."""
        relpath = self._relpath(filepath)
        conn = self._connect_db()
        with conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT v.version_id, v.created_ts, v.user, v.comment
                FROM versions v
                JOIN files f ON f.file_id = v.file_id
                WHERE f.path = ?
                ORDER BY v.created_ts DESC
            """, (relpath,))
            rows = cur.fetchall()
        conn.close()
        return rows

    def restore_version(self, filepath: str, version_id: int):
        """
        Restore the specified version into the file path (overwrite atomically).
        """
        relpath = self._relpath(filepath)
        fullpath = self._fullpath(relpath)

        conn = self._connect_db()
        with conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT vb.block_hash, vb.block_size
                FROM version_blocks vb
                JOIN versions v ON v.version_id = vb.version_id
                JOIN files f ON f.file_id = v.file_id
                WHERE f.path = ? AND v.version_id = ?
                ORDER BY vb.position
            """, (relpath, version_id))
            rows = cur.fetchall()

        if not rows:
            raise ValueError(f"No blocks found for version {version_id} of {relpath}")

        # ensure parent dir exists
        parent = os.path.dirname(fullpath)
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)

        tmpname = fullpath + f".restore.tmp.{uuid4().hex}"
        with open(tmpname, "wb") as out:
            for block_hash, block_size in rows:
                block_path = os.path.join(self.blocks_dir, block_hash)
                if not os.path.exists(block_path):
                    raise FileNotFoundError(f"Missing block file: {block_path}")
                with open(block_path, "rb") as bf:
                    data = bf.read()
                    out.write(data)
            try:
                out.flush()
                os.fsync(out.fileno())
            except Exception:
                pass

        os.replace(tmpname, fullpath)
        logger.info("Restored version %d to %s", version_id, relpath)

    def delete_version(self, version_id: int):
        """
        Delete a version record and decrement block refcounts.
        The actual block files with refcount <= 0 will be removed on garbage_collect().
        """
        conn = self._connect_db()
        try:
            with conn:
                cur = conn.cursor()

                cur.execute("SELECT block_hash FROM version_blocks WHERE version_id = ?", (version_id,))
                rows = cur.fetchall()
                if not rows:
                    logger.warning("No blocks found for version %s", version_id)
                else:
                    for (h,) in rows:
                        cur.execute("UPDATE block_refcount SET refcount = refcount - 1 WHERE block_hash = ?", (h,))
                
                cur.execute("DELETE FROM versions WHERE version_id = ?", (version_id,))
            logger.info("Deleted version %d (blocks decremented)", version_id)
        finally:
            conn.close()

    def garbage_collect(self):
        """Remove block files that have refcount <= 0 and clean their DB entries."""
        conn = self._connect_db()
        try:
            with conn:
                cur = conn.cursor()
                cur.execute("SELECT block_hash FROM block_refcount WHERE refcount <= 0")
                rows = cur.fetchall()
                for (h,) in rows:
                    block_path = os.path.join(self.blocks_dir, h)
                    try:
                        if os.path.exists(block_path):
                            os.remove(block_path)
                            logger.debug("Removed block file %s", block_path)
                    except Exception as e:
                        logger.warning("Could not remove block %s: %s", block_path, e)
                    cur.execute("DELETE FROM block_refcount WHERE block_hash = ?", (h,))
            logger.info("Garbage collect completed")
        finally:
            conn.close()

    
    # Utilities

    def get_version_blocks(self, version_id: int):
        """Return list of (position, block_hash, block_size)"""
        conn = self._connect_db()
        with conn:
            cur = conn.cursor()
            cur.execute("SELECT position, block_hash, block_size FROM version_blocks WHERE version_id = ? ORDER BY position", (version_id,))
            rows = cur.fetchall()
        conn.close()
        return rows
    
    def close(self):
        """
        Cleanly close any open SQLite connections and flush buffers.
        Since this class opens short-lived connections per method,
        this is just a safety placeholder for Windows cleanup.
        """
        try:
            # Force garbage collection to close any SQLite handles
            import gc
            gc.collect()
            logger.debug("StorageManager cleanup complete.")
        except Exception as e:
            logger.warning(f"Cleanup failed: {e}")

