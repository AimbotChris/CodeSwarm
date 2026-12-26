"""Small native dark theme shared by CodeSwarm desktop tools (no dependencies)."""
from tkinter import ttk

BG = '#202326'
SURFACE = '#282c2f'
TEXT = '#f3f1e9'
MUTED = '#b9b9b2'
BORDER = '#828580'
AMBER = '#f7b52c'
ON_AMBER = '#191d1e'
SELECTED = '#413521'
HOVER = '#35393b'
PRESSED = '#414547'
DISABLED = '#383b3b'
AMBER_HOVER = '#ffc956'
AMBER_PRESSED = '#dfa020'


def apply_theme(root):
    root.configure(background=BG)
    root.option_add('*Font', ('DejaVu Sans', 11))
    root.option_add('*Background', BG)
    root.option_add('*Foreground', TEXT)
    root.option_add('*insertBackground', TEXT)
    root.option_add('*selectBackground', AMBER)
    root.option_add('*selectForeground', ON_AMBER)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=BG, foreground=TEXT, font=('DejaVu Sans', 11))
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=TEXT)
    style.configure('Muted.TLabel', foreground=MUTED)
    style.configure('Title.TLabel', font=('DejaVu Sans', 24, 'bold'))
    style.configure('TButton', background=SURFACE, foreground=TEXT, bordercolor=BORDER,
                    padding=(18, 13), relief='flat', focusthickness=2, focuscolor=AMBER)
    style.map('TButton', background=[('disabled', DISABLED), ('pressed', PRESSED), ('active', HOVER)],
              foreground=[('disabled', MUTED)], bordercolor=[('focus', AMBER)])
    style.configure('Primary.TButton', background=AMBER, foreground=ON_AMBER, focuscolor=ON_AMBER,
                    font=('DejaVu Sans', 11, 'bold'))
    style.map('Primary.TButton', background=[('disabled', DISABLED), ('pressed', AMBER_PRESSED), ('active', AMBER_HOVER)],
              foreground=[('disabled', MUTED), ('!disabled', ON_AMBER)])
    style.configure('Selected.TButton', background=SELECTED, foreground=AMBER, bordercolor=AMBER)
    style.configure('TEntry', fieldbackground=ON_AMBER, foreground=TEXT, insertcolor=TEXT, padding=10,
                    selectbackground=AMBER, selectforeground=ON_AMBER, bordercolor=BORDER)
    style.map('TEntry', fieldbackground=[('readonly', SURFACE), ('disabled', DISABLED)],
              foreground=[('readonly', TEXT)], bordercolor=[('focus', AMBER)])
    style.configure('TCombobox', fieldbackground=ON_AMBER, background=SURFACE, foreground=TEXT, padding=8)
    style.map('TCombobox', fieldbackground=[('readonly', SURFACE)], foreground=[('readonly', TEXT)],
              bordercolor=[('focus', AMBER)])
    style.configure('TNotebook', background=BG, borderwidth=0)
    style.configure('TNotebook.Tab', padding=(18, 10), background=SURFACE)
    style.map('TNotebook.Tab', background=[('selected', SELECTED)], foreground=[('selected', AMBER)])
    style.configure('Vertical.TScrollbar', background=BORDER, troughcolor=BG,
                    bordercolor=BG, lightcolor=BORDER, darkcolor=BORDER, arrowcolor=TEXT)
    style.map('Vertical.TScrollbar', background=[('active', MUTED), ('pressed', AMBER)])
    style.configure('TSeparator', background=BORDER)
    for control in ('TRadiobutton', 'TCheckbutton'):
        style.configure(control, padding=6, focuscolor=AMBER, indicatorforeground=ON_AMBER)
        style.map(control, background=[('active', HOVER)], indicatorbackground=[('selected', AMBER)])
    return style


def scroll_frame(root, padding=24):
    """Scrollable native content with keyboard focus reveal and responsive copy."""
    import tkinter as tk
    container = ttk.Frame(root)
    container.pack(fill='both', expand=True)
    canvas = tk.Canvas(container, background=BG, highlightthickness=0)
    bar = ttk.Scrollbar(container, command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side='right', fill='y'); canvas.pack(side='left', fill='both', expand=True)
    frame = ttk.Frame(canvas, padding=padding)
    item = canvas.create_window(0, 0, window=frame, anchor='nw')
    frame.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
    def resize(event):
        canvas.itemconfigure(item, width=event.width)
        available = max(100, event.width - padding * 2)
        def wrap(parent):
            for child in parent.winfo_children():
                if child.winfo_class() == 'TLabel' and int(str(child.cget('wraplength') or 0)):
                    parent_width = child.master.winfo_width()
                    target = min(available, parent_width - 16) if parent_width > 1 else available
                    child.configure(wraplength=max(100, target))
                wrap(child)
        wrap(frame)
    canvas.bind('<Configure>', resize)
    root.bind('<Button-4>', lambda e: canvas.yview_scroll(-1, 'units'))
    root.bind('<Button-5>', lambda e: canvas.yview_scroll(1, 'units'))
    root.bind('<MouseWheel>', lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
    def reveal(event):
        child = event.widget
        if str(child).startswith(str(frame)+'.'):
            root.update_idletasks()
            y = child.winfo_rooty()-frame.winfo_rooty()
            height = max(1, frame.winfo_height())
            if y < canvas.canvasy(0): canvas.yview_moveto(y/height)
            elif y+child.winfo_height() > canvas.canvasy(0)+canvas.winfo_height():
                canvas.yview_moveto((y+child.winfo_height()-canvas.winfo_height())/height)
    root.bind('<FocusIn>', reveal, add='+')
    return frame
