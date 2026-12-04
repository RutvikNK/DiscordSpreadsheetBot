import os
import re
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from typing import List, Tuple

def is_valid_text(val: any) -> bool:
    """Validates that the content is a non-empty string and not a Google Sheets error or loading value."""
    if val is None:
        return False
    if not isinstance(val, str):
        return False
        
    val_stripped = val.strip()
    if not val_stripped:
        return False
        
    val_upper = val_stripped.upper()
    
    # Direct check for known error strings and transient loading placeholders
    errors = {
        "#NULL!",
        "#DIV/0!",
        "#VALUE!",
        "#REF!",
        "#NAME?",
        "#NUM!",
        "#N/A",
        "#ERROR!",
        "#SPILL!",
        "#CALC!",
        "!REF",
        "!REF!",
        "REF!",
        "#REF",
        "LOADING...",
        "LOADING…",
        "#LOADING!",
    }
    
    if val_upper in errors:
        return False
        
    # Check for any variation of formula errors starting with '#' or '!'
    if val_upper.startswith("#") or val_upper.startswith("!"):
        # Remove typical error characters to check core error code
        core = val_upper.replace("#", "").replace("!", "").replace("?", "").strip()
        if core in {"NULL", "DIV/0", "VALUE", "REF", "NAME", "NUM", "N/A", "NA", "ERROR", "SPILL", "CALC", "LOADING"}:
            return False
            
    return True

# Setup Google Sheets API credentials

SCOPE = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive",
]

_client = None


def get_client() -> gspread.Client:
    global _client
    if _client is None:
        creds_file = os.getenv("SERVICE_ACCOUNT_FILE", "service_account.json")
        if not os.path.exists(creds_file):
            raise FileNotFoundError(f"Service account file {creds_file} not found.")
        creds = ServiceAccountCredentials.from_json_keyfile_name(creds_file, SCOPE)
        _client = gspread.authorize(creds)
    return _client


def extract_sheet_id(url_or_id: str) -> str:
    """Extracts the sheet ID from a full Google Sheets URL or returns it if already an ID."""
    match = re.search(r"/d/([a-zA-Z0-9-_]+)", url_or_id)
    if match:
        return match.group(1)
    return url_or_id


def verify_sheet_access(sheet_id: str) -> bool:
    """Checks if the service account can access the sheet."""
    try:
        get_client().open_by_key(sheet_id)
        return True
    except Exception as err:
        print(f"Error accessing sheet {sheet_id}: {err}")
        return False


def get_unanswered_questions(sheet_id: str) -> List[Tuple[int, str]]:
    """Returns a list of tuples (row_number, question_text) where the answer cell is empty."""
    try:
        sheet = get_client().open_by_key(sheet_id).sheet1
        # Get all values in columns A and B
        values = sheet.get("A:B")

        results = []
        for index, row in enumerate(values):
            row_num = index + 1
            if len(row) >= 1:
                question = row[0]
                if is_valid_text(question):
                    # Check if answer column is empty
                    if len(row) < 2 or row[1].strip() == "":
                        results.append((row_num, question.strip()))
        return results
    except Exception as e:
        print(f"Error reading questions from sheet {sheet_id}: {e}")
        return []


def get_answer(sheet_id: str, row_number: int) -> str:
    """Gets the current answer from column B for the specific row."""
    try:
        sheet = get_client().open_by_key(sheet_id).sheet1
        val = sheet.cell(row_number, 2).value
        return val if is_valid_text(val) else ""
    except Exception as e:
        print(f"Error reading answer from sheet {sheet_id}: {e}")
        return ""


def write_answer(sheet_id: str, row_number: int, answer: str) -> bool:
    """Writes the answer to column B for the specific row."""
    try:
        sheet = get_client().open_by_key(sheet_id).sheet1
        # Update cell in column B (col 2)
        sheet.update_cell(row_number, 2, answer)
        return True
    except Exception as e:
        print(f"Error writing answer to sheet {sheet_id}: {e}")
        return False
