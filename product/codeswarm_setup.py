"""Local onboarding progress, separate from connection and account readiness."""
import json
import os
from pathlib import Path
import tempfile

STEP_COUNT = 5

def state_path():
    return Path.home() / '.local/state/code-swarm/setup.json'

def read_setup(path=None):
    try:
        data = json.loads((path or state_path()).read_text())
        step = data.get('step', 0)
        if type(step) is not int or not 0 <= step <= STEP_COUNT:
            return 0
        version = data.get('version', 1)
        if version == 1:
            # Old order: name, tools, network, desktop. Revisit networking when
            # an unfinished old guide migrates; preserve completed guides.
            return (0, 1, 1, 1, 5)[step] if step <= 4 else 0
        if version == 2:
            return (0, 1, 1, 1, 5)[step] if step <= 4 else 0
        return step if version == 3 else 0
    except (OSError, ValueError, AttributeError):
        return 0

def save_setup(step, path=None):
    if type(step) is not int or not 0 <= step <= STEP_COUNT:
        raise ValueError('Invalid setup step')
    path = path or state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.setup-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump({'version': 3, 'step': step}, stream)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)

def setup_complete():
    return read_setup() == STEP_COUNT
