"""Helpers shared by the scripts of sync/ (standard library only).

The scripts put their own folder first on sys.path (python3 -I leaves it
out), so `from lib.files import write_changed` works from any of them.
"""
