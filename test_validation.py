import sys
from unittest.mock import MagicMock

# Mock external dependencies not needed for unit testing is_valid_text
sys.modules['gspread'] = MagicMock()
sys.modules['oauth2client'] = MagicMock()
sys.modules['oauth2client.service_account'] = MagicMock()

from sheets import is_valid_text

def run_tests():
    # Test cases: (value, expected_result)
    test_cases = [
        # Valid text cases
        ("What is your name?", True),
        ("Valid question text.", True),
        ("Hello, world!", True),
        ("This is #1 answer!", True),
        ("Not a formula error: REF is a word.", True),
        ("VALUE is also a word.", True),
        ("What happened while loading the wagon?", True),
        
        # Null, empty, non-string cases
        (None, False),
        ("", False),
        ("   ", False),
        (123, False),
        (["list"], False),
        
        # Exact Google Sheets error cases
        ("#NULL!", False),
        ("#DIV/0!", False),
        ("#VALUE!", False),
        ("#REF!", False),
        ("#NAME?", False),
        ("#NUM!", False),
        ("#N/A", False),
        ("#ERROR!", False),
        ("#SPILL!", False),
        ("#CALC!", False),
        
        # Google Sheets loading placeholder cases
        ("Loading...", False),
        ("loading...", False),
        ("  Loading...  ", False),
        ("LOADING...", False),
        ("Loading…", False),
        ("#LOADING!", False),
        ("!LOADING", False),
        
        # User/Alternate error cases
        ("!REF", False),
        ("!REF!", False),
        ("REF!", False),
        ("#REF", False),
        ("!VALUE!", False),
        ("#DIV/0", False),
        ("!NULL", False),
        ("#NAME", False),
    ]

    failed = 0
    print("Running sheets.is_valid_text tests...\n")
    for val, expected in test_cases:
        result = is_valid_text(val)
        status = "PASS" if result == expected else "FAIL"
        if status == "FAIL":
            failed += 1
            print(f"FAIL: input={repr(val)}, expected={expected}, got={result}")
        else:
            print(f"PASS: input={repr(val)} -> {result}")

    print(f"\nTest run complete: {len(test_cases) - failed}/{len(test_cases)} passed.")
    if failed > 0:
        sys.exit(1)
    else:
        print("All tests passed successfully!")
        sys.exit(0)

if __name__ == "__main__":
    run_tests()
