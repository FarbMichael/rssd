from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="RSS background CLI tool")

def get_app_dir() -> Path:
    """
    Returns app directory path
    Linux: ~ /.local / share / rssd /
    """
    home= Path.home()
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "rss_cli"
    return home / ".local" / "share" / "rssd"

def get_db_path() -> Path:
    """
    Returns db file path
    """
    app_dir = get_app_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir / "rssd.db"

def connect_db() -> sqlite3.Connection:
    """
    Opens SQLite connection. We enable foreign keys and set a row factory so
    rows can be accessed by column name.
    """

    db_path = get_db_path()
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    return connection

def init_db(connection: sqlite3.Connection) -> None:
    """
    Creates tables if they dont exist
    feeds: list of wanted feeds.
    items: list of articles from a feed.

    """

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS feeds (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            url           TEXT NOT NULL UNIQUE,
            title         TEXT,
            etag          TEXT,
            last_modified TEXT,
            last_checked  TEXT
        );

        CREATE TABLE IF NOT EXISTS items (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            feed_id       INTEGER NOT NULL,
            title         TEXT,
            link          TEXT,
            published_ts  INTEGER,
            summary       TEXT,
            seen          INTEGER NOT NULL DEFAULT 0,
            guid          TEXT NOT NULL,
            created_ts    INTEGER NOT NULL DEFAULT (strftime('%s','now')),

            FOREIGN KEY(feed_id) REFERENCES feeds(id) ON DELETE CASCADE,
            UNIQUE(feed_id, guid)
        );

        CREATE INDEX IF NOT EXISTS idx_items_published
        ON items(published_ts DESC);

        CREATE INDEX IF NOT EXISTS idx_items_seen
        ON items(seen);
        """

    )
    connection.commit()

def is_it_id(s: str)->bool:
    """

    :param s: the user input after the remove command
    :return: true if the str is digit - id.
    """
    s = s.strip()
    return s.isdigit()

def remove_feed(connection: sqlite3.Connection, identifier: str) -> int:
    """
    remove feeds by id or url.
    :param connection: the db connection.
    :param identifier: can be url or id of the feed.
    :return:  1 for deleted and 0 for no deleted.
    """
    identifier = identifier.strip()
    if not identifier:# empty
        raise ValueError("Empty identifier")
    # identifier is id
    if is_it_id(identifier):
        feed_id = int(identifier)
        cur = connection.execute("DELETE FROM feeds WHERE id = ?", (feed_id,))
        connection.commit()
        return cur.rowcount

    # identifier is url
    cur = connection.execute("DELETE FROM feeds WHERE url = ?", (identifier,))
    connection.commit()
    return cur.rowcount

def add_feed(connection: sqlite3.Connection, url: str) -> int:
    """
    Insert a feed URL.
    :return:  feed id, If it already exists, returns existing id.
    """
    url = url.strip()
    if not url:
        raise ValueError("Empty URL")

    try:
        cur = connection.execute("INSERT INTO feeds (url) VALUES (?)", (url,))
        connection.commit()
        return int(cur.lastrowid)
    except sqlite3.IntegrityError:
        row = connection.execute("SELECT id FROM feeds WHERE url = ?", (url,)).fetchone()
        if row is None:
            raise
        return int(row["id"])

def get_list_feeds(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    """
    :param connection: the db connection.
    :return: all feeds in a list.
    """
    return connection.execute("SELECT id, url, COALESCE(title,'') AS title,COALESCE(last_checked,'') AS last_checked FROM feeds ORDER BY id ASC").fetchall()

def graphics() -> tuple[Console, Table]:
    console = Console()
    table = Table(title="Subscribed Feeds", show_lines=True)
    table.add_column("ID", style="bold", no_wrap=True)
    table.add_column("Title")
    table.add_column("URL")
    table.add_column("Last checked", no_wrap=True)

    return console, table

### Commands
@app.command()
def init() -> None:
    """

    Initializing the db.
    """
    connection = connect_db()
    try:
        init_db(connection)
        typer.echo("Initialized db")
    finally:
        connection.close()

@app.command()
def remove(identifier: str) -> None:
    """
    Remove a feed.
    :param the identifier to remove, could be id or url:
    :examples: remove 2
               remove https://www.theverge.com/rss/index.xml

    """
    connection = connect_db()
    try:
        init_db(connection)
        deleted = remove_feed(connection, identifier)
        # not removed
        if deleted == 0:
            typer.echo("No matching feed found.")
            raise typer.Exit(code=1)
        # removed
        typer.echo(f"Removed feed.")

    except ValueError as e:
        typer.echo(f"ERROR: {e}")
        raise typer.Exit(code=1)
    finally:
        connection.close()

@app.command()
def add(url: str) -> None:
    """
    Adds a new RSS feed to the db.
    :param url: the url to add.
    :return: None
    """

    connection = connect_db()
    try:
        init_db(connection)
        feed_id = add_feed(connection, url)
        typer.echo(f"Added feed id = {feed_id}: {url.strip()}")

    except ValueError as e:
        typer.echo(f"ERROR: {e}")
        raise typer.Exit(code=1)
    finally:
        connection.close()

@app.command()
def feeds() -> None:
    """
    prints all available feeds.
    :return: None
    """
    connection = connect_db()
    try:
        init_db(connection)
        rows = get_list_feeds(connection)
        if not rows:
            typer.echo("No feeds. Add one with: python rssd.py add <url>")
            return

        console, table = graphics()
        for row in rows:
            table.add_row(str(row["id"]),row["title"], row["url"], row["last_checked"])
        console.print(table)
    finally:
        connection.close()

if __name__ == "__main__":
    app()