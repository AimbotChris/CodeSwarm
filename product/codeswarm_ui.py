"""Small native dark theme shared by CodeSwarm desktop tools (no dependencies)."""
from tkinter import ttk

BG = '#101010'
SURFACE = '#1e1e1e'
TEXT = '#eeeeee'
MUTED = '#b5b5b5'
BORDER = '#414141'


def apply_theme(root):
    root.configure(background=BG)
    root.option_add('*Font', ('DejaVu Sans', 11))
    root.option_add('*Background', BG)
    root.option_add('*Foreground', TEXT)
    root.option_add('*insertBackground', TEXT)
    root.option_add('*selectBackground', '#3b4e73')
    root.option_add('*selectForeground', '#ffffff')
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=BG, foreground=TEXT, font=('DejaVu Sans', 11))
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=TEXT)
    style.configure('Muted.TLabel', foreground=MUTED)
    style.configure('Title.TLabel', font=('DejaVu Sans', 24, 'bold'))
    style.configure('TButton', background=SURFACE, foreground=TEXT, bordercolor=BORDER,
                    padding=(18, 13), relief='flat', focusthickness=2, focuscolor='#9bbcff')
    style.map('TButton', background=[('disabled', '#191919'), ('pressed', '#404040'), ('active', '#303030')],
              foreground=[('disabled', '#858585')], bordercolor=[('focus', '#9bbcff')])
    style.configure('Primary.TButton', background=TEXT, foreground=BG)
    style.map('Primary.TButton', background=[('disabled', '#555555'), ('pressed', '#bbbbbb'), ('active', '#ffffff')],
              foreground=[('disabled', '#cccccc'), ('!disabled', BG)])
    style.configure('TEntry', fieldbackground=SURFACE, foreground=TEXT, insertcolor=TEXT, padding=10, bordercolor=BORDER)
    style.map('TEntry', fieldbackground=[('readonly', SURFACE), ('disabled', '#191919')], foreground=[('readonly', TEXT)])
    style.configure('TCombobox', fieldbackground=SURFACE, background=SURFACE, foreground=TEXT, padding=8)
    style.map('TCombobox', fieldbackground=[('readonly', SURFACE)], foreground=[('readonly', TEXT)])
    style.configure('TNotebook', background=BG, borderwidth=0)
    style.configure('TNotebook.Tab', padding=(18, 10), background=SURFACE)
    style.map('TNotebook.Tab', background=[('selected', BG)], foreground=[('selected', TEXT)])
    style.configure('Vertical.TScrollbar', background=BORDER, troughcolor=BG,
                    bordercolor=BG, lightcolor=BORDER, darkcolor=BORDER, arrowcolor=TEXT)
    style.map('Vertical.TScrollbar', background=[('active', '#555555'), ('pressed', '#666666')])
    style.configure('TSeparator', background=BORDER)
    style.configure('TRadiobutton', padding=6)
    style.configure('TCheckbutton', padding=6)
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
