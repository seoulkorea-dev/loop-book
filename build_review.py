"""Compatibility entry point for the existing publishing workflow."""
import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).resolve().parent / 'scripts/build_html.py'), run_name='__main__')
