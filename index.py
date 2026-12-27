"""Build and query a versioned SQLite fingerprint catalogue."""

from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
import sqlite3

from fingerprint import VERSION, fingerprint
from Parser import SUPPORTED_EXTENSIONS, load_audio


def build_index(catalogue, database):
    catalogue = Path(catalogue)
    database = Path(database)
    if not catalogue.is_dir():
        raise ValueError(f"Catalogue directory does not exist: {catalogue}")

    tracks = sorted(
        path for path in catalogue.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not tracks:
        raise ValueError(f"No supported audio in {catalogue}")
    if database.suffix.lower() in SUPPORTED_EXTENSIONS:
        raise ValueError("Use a database filename such as catalogue.sqlite")

    with NamedTemporaryFile(dir=database.parent, prefix=".fingerprints-", delete=False) as file:
        temporary = Path(file.name)
    try:
        with closing(sqlite3.connect(temporary)) as connection, connection:
            connection.executescript("""
                CREATE TABLE metadata (version TEXT NOT NULL);
                CREATE TABLE tracks (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
                CREATE TABLE fingerprints (
                    anchor_bin INTEGER NOT NULL,
                    target_bin INTEGER NOT NULL,
                    delta INTEGER NOT NULL,
                    track_id INTEGER NOT NULL REFERENCES tracks(id),
                    frame INTEGER NOT NULL
                );
            """)
            connection.execute("INSERT INTO metadata VALUES (?)", (VERSION,))
            for path in tracks:
                audio, _ = load_audio(path)
                name = path.relative_to(catalogue).as_posix()
                track_id = connection.execute(
                    "INSERT INTO tracks (name) VALUES (?)", (name,)
                ).lastrowid
                connection.executemany(
                    "INSERT INTO fingerprints VALUES (?, ?, ?, ?, ?)",
                    ((*key, track_id, frame) for key, frame in fingerprint(audio)),
                )
            connection.execute("""
                CREATE INDEX lookup ON fingerprints
                    (anchor_bin, target_bin, delta, track_id, frame)
            """)
        temporary.replace(database)
    finally:
        temporary.unlink(missing_ok=True)
    return len(tracks)


def match(database, audio):
    """Return track/offset votes, catalogue names, and query fingerprint count."""
    query = defaultdict(list)
    count = 0
    for key, frame in fingerprint(audio):
        query[key].append(frame)
        count += 1

    votes = Counter()
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        version = connection.execute("SELECT version FROM metadata").fetchone()
        if version != (VERSION,):
            raise ValueError("Unsupported fingerprint index version. Rebuild the catalogue.")
        names = dict(connection.execute("SELECT id, name FROM tracks"))
        for key, query_frames in query.items():
            rows = connection.execute("""
                SELECT track_id, frame FROM fingerprints
                WHERE anchor_bin = ? AND target_bin = ? AND delta = ?
                LIMIT 501
            """, key).fetchall()
            if len(rows) > 500:
                continue
            votes.update(
                (track_id, frame - query_frame)
                for track_id, frame in rows
                for query_frame in query_frames
            )
    return votes, names, count
