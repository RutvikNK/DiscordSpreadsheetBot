import sqlite3
from typing import Optional, List, Tuple

DB_PATH = 'bot.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Stores the primary link between a Discord channel and a Google Sheet ID.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS channel_links (
            channel_id INTEGER PRIMARY KEY,
            sheet_id TEXT NOT NULL
        )
    ''')
    
    # Tracks questions sent to Discord to map replies back to the sheet.
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tracked_questions (
            message_id INTEGER PRIMARY KEY,
            channel_id INTEGER NOT NULL,
            sheet_id TEXT NOT NULL,
            row_number INTEGER NOT NULL,
            answered BOOLEAN DEFAULT 0,
            author_id INTEGER
        )
    ''')
    
    # Try migrating if column doesn't exist
    try:
        cursor.execute('ALTER TABLE tracked_questions ADD COLUMN author_id INTEGER')
    except sqlite3.OperationalError:
        pass # Column already exists
        
    try:
        cursor.execute('ALTER TABLE tracked_questions ADD COLUMN question_text TEXT')
    except sqlite3.OperationalError:
        pass # Column already exists
    
    # Tracks subsequent replies to questions for update/overwrite options
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tracked_replies (
            message_id INTEGER PRIMARY KEY,
            channel_id INTEGER NOT NULL,
            sheet_id TEXT NOT NULL,
            row_number INTEGER NOT NULL,
            author_id INTEGER NOT NULL
        )
    ''')
    
    conn.commit()
    conn.close()

def set_channel_link(channel_id: int, sheet_id: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO channel_links (channel_id, sheet_id)
        VALUES (?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET sheet_id=excluded.sheet_id
    ''', (channel_id, sheet_id))
    conn.commit()
    conn.close()

def get_channel_link(channel_id: int) -> Optional[str]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT sheet_id FROM channel_links WHERE channel_id = ?', (channel_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def delete_channel_link(channel_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM channel_links WHERE channel_id = ?', (channel_id,))
    conn.commit()
    conn.close()

def get_all_linked_sheets() -> List[str]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT DISTINCT sheet_id FROM channel_links')
    rows = cursor.fetchall()
    conn.close()
    return [row[0] for row in rows]

def get_channels_for_sheet(sheet_id: str) -> List[int]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT channel_id FROM channel_links WHERE sheet_id = ?', (sheet_id,))
    rows = cursor.fetchall()
    conn.close()
    return [row[0] for row in rows]

def is_question_tracked(channel_id: int, sheet_id: str, row_number: int, question_text: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT 1 FROM tracked_questions
        WHERE channel_id = ? AND sheet_id = ? AND row_number = ? AND question_text = ?
    ''', (channel_id, sheet_id, row_number, question_text))
    row = cursor.fetchone()
    conn.close()
    return bool(row)

def add_tracked_question(message_id: int, channel_id: int, sheet_id: str, row_number: int, question_text: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO tracked_questions (message_id, channel_id, sheet_id, row_number, question_text)
        VALUES (?, ?, ?, ?, ?)
    ''', (message_id, channel_id, sheet_id, row_number, question_text))
    conn.commit()
    conn.close()

def get_tracked_question(message_id: int) -> Optional[Tuple[int, str, int, bool, Optional[int], Optional[str]]]:
    """Returns (channel_id, sheet_id, row_number, answered, author_id, question_text)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT channel_id, sheet_id, row_number, answered, author_id, question_text 
        FROM tracked_questions WHERE message_id = ?
    ''', (message_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def get_unanswered_message_ids(channel_id: int, sheet_id: str) -> list[int]:
    """Returns a list of message_ids for unanswered questions in a specific channel."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT message_id FROM tracked_questions
        WHERE channel_id = ? AND sheet_id = ? AND answered = 0
    ''', (channel_id, sheet_id))
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]

def delete_tracked_question(message_id: int):
    """Deletes a tracked question from the database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        DELETE FROM tracked_questions WHERE message_id = ?
    ''', (message_id,))
    conn.commit()
    conn.close()

def mark_question_answered(message_id: int, author_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE tracked_questions 
        SET answered = 1, author_id = ? 
        WHERE message_id = ?
    ''', (author_id, message_id))
    conn.commit()
    conn.close()

def add_tracked_reply(message_id: int, channel_id: int, sheet_id: str, row_number: int, author_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO tracked_replies (message_id, channel_id, sheet_id, row_number, author_id)
        VALUES (?, ?, ?, ?, ?)
    ''', (message_id, channel_id, sheet_id, row_number, author_id))
    conn.commit()
    conn.close()

def get_tracked_reply(message_id: int) -> Optional[Tuple[int, str, int, int]]:
    """Returns (channel_id, sheet_id, row_number, author_id)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT channel_id, sheet_id, row_number, author_id 
        FROM tracked_replies WHERE message_id = ?
    ''', (message_id,))
    row = cursor.fetchone()
    conn.close()
    return row
