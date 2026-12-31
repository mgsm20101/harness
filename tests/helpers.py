from pathlib import Path
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

installer = module('installer', BASE / 'tools/install.py')
validator = module('validator', BASE / 'payload/.claude/harness/tools/validate.py')
scanner = module('scanner', BASE / 'payload/.claude/harness/tools/scan.py')
versioner = module('versioner', BASE / 'payload/.claude/harness/tools/version.py')
HOOKS = BASE / 'payload/.claude/harness/tools/hooks.py'
hooks = module('hooks', HOOKS)
danger = hooks.danger()

def snapshot(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}

def sh_works():
    sh = shutil.which('sh')
    if not sh:
        return False
    try:
        return subprocess.run([sh, '-c', 'true'], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
