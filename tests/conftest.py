"""
tests/conftest.py
─────────────────────────────────────────────────────────
Puts function_app/ on sys.path once, for every test module.
Replaces the sys.path.insert boilerplate that was copy-pasted
into the top of each test file.
─────────────────────────────────────────────────────────
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "function_app"))
