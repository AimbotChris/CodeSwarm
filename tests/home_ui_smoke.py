#!/usr/bin/python3
"""Run with xvfb-run on Debian; synthetic UI state, no real setup actions."""
from pathlib import Path
import runpy
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'product'))
home = runpy.run_path(str(ROOT / 'product/code-swarm-home'))
root = tk.Tk()
app = home['Home'](root, preview=True)
root.geometry('700x620')
root.update()
for page in ('Home', 'Settings', 'Remote', 'Help', 'Setup'):
    app.show(page); root.update()
    assert app.canvas.winfo_height() > 200
    # Header and persistent footer must not be squeezed by body content.
    for button in app.nav:
        assert button.winfo_width() >= button.winfo_reqwidth(), page
    for child in app.body.winfo_children():
        if child.winfo_class() == 'TButton':
            child.focus_force(); root.update()
            assert child.winfo_rooty() >= app.canvas.winfo_rooty() - 2
            assert child.winfo_rooty()+child.winfo_height() <= app.canvas.winfo_rooty()+app.canvas.winfo_height()+2
app.step = 0
for _ in home['STEPS']: app.advance()
assert app.page == 'Home'
app.restart_setup(); assert app.step == 0 and app.page == 'Setup'
with patch('subprocess.Popen') as launch:
    app.tool('code-swarm-name')
    launch.assert_not_called()
# Verify readiness signal without launching tools or network work.
with tempfile.TemporaryDirectory() as directory:
    marker = Path(directory)/'ready'
    app.preview = False
    with patch.dict('os.environ', CODE_SWARM_HOME_READY=str(marker)):
        app.mapped(type('Event', (), {'widget':root})())
        assert marker.read_text() == 'Home mapped\n'
        app.mapped(type('Event', (), {'widget':root})())
root.destroy()
print('PASS native Home: compact navigation, keyboard scroll, skip/resume, preview safety, readiness marker')
