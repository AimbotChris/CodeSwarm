"""Append-only box event history (/var/lib/code-swarm/history.jsonl)."""
import json
import os
from pathlib import Path
import time

DEFAULT_PATH = Path('/var/lib/code-swarm/history.jsonl')


def append_event(event_type, data=None, path=None):
    target = Path(path or DEFAULT_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {'ts': round(time.time(), 3), 'event': str(event_type)}
    if isinstance(data, dict):
        for k, v in data.items():
            if k not in ('ts', 'event'):
                record[k] = v
    line = json.dumps(record, separators=(',', ':'), sort_keys=True) + '\n'
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, 'a', encoding='utf-8') as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
    return record


def read_events(path=None, limit=50):
    target = Path(path or DEFAULT_PATH)
    if not target.is_file():
        return []
    events = []
    try:
        for line in target.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                if isinstance(parsed, dict):
                    events.append(parsed)
            except ValueError:
                continue
    except OSError:
        return []
    return events[-limit:] if limit else events
