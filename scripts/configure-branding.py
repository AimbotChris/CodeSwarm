#!/usr/bin/env python3
"""Brand installer initrds and the installed shell, without changing disk policy."""
from pathlib import Path
import subprocess


def configure(source, root):
    def put(base, name, text, mode=0o644):
        path = root / 'config' / base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text); path.chmod(mode)
        return path
    def copy(base, name, origin):
        path = root / 'config' / base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((source / origin).read_bytes())
        return path
    # Use live-build's supported includes.installer path: these files enter both
    # initrds before the first language/password/disk screen, not just the ISO menu.
    gtkrc = (source / 'config/branding/gtkrc').read_text()
    for name in ('etc/gtk-2.0/gtkrc', 'usr/share/themes/CodeSwarm/gtk-2.0/gtkrc'):
        put('includes.installer', name, gtkrc)
    mark = (source / 'brand/code-swarm-mark-dark.svg').read_text()
    mark = mark[mark.index('<svg'):].replace('<svg ', '<svg x="24" y="14" width="68" height="58" ', 1)
    banner = f'''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="88">
<rect width="640" height="88" fill="#202326"/>{mark}
<text x="112" y="39" fill="#f3f1e9" font-family="DejaVu Sans" font-size="24" font-weight="bold">CodeSwarm OS</text>
<text x="112" y="65" fill="#b9b9b2" font-family="DejaVu Sans" font-size="14">Set up your coding computer · Built on Debian</text></svg>'''
    banner_svg = put('includes.installer', 'usr/share/graphics/codeswarm-banner.svg', banner)
    graphics = banner_svg.parent
    subprocess.run(['rsvg-convert', str(banner_svg), '-o', str(graphics / 'logo_installer.png')], check=True)
    (graphics / 'logo_installer_dark.png').write_bytes((graphics / 'logo_installer.png').read_bytes())
    put('includes.installer', 'usr/share/graphics/logo_installer.ini', '[banner]\nlabel-position=right\nexpand-direction=right\n')
    put('includes.installer', 'etc/issue', 'CodeSwarm OS installer — Built on Debian\n')
    splash = banner.replace('width="640" height="88"', 'width="640" height="480"', 1).replace('<rect width="640" height="88"', '<rect width="640" height="480"', 1)
    splash_svg = put('includes.binary', 'isolinux/codeswarm-splash.svg', splash)
    subprocess.run(['rsvg-convert', str(splash_svg), '-o', str(splash_svg.with_suffix('.png'))], check=True)
    # Installed boot menu and greeter use the same identity. Authentication stays
    # in Debian's stock LightDM/PAM stack; no autologin or account data is added.
    grub_fonts = (
        ('DejaVuSans-Bold-24.pf2', '24', Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')),
        ('DejaVuSansMono-14.pf2', '14', Path('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf')),
    )
    generated_fonts = []
    for font_name, size, font_source in grub_fonts:
        if font_source.is_file():
            out = root / 'config/includes.binary/boot/grub/themes/codeswarm' / font_name
            out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['grub-mkfont', '-s', size, str(font_source), '-o', str(out)], check=True)
            generated_fonts.append((font_name, out.read_bytes()))
    for base in ('includes.chroot', 'includes.binary'):
        prefix = 'usr/share/grub/themes/codeswarm/' if base == 'includes.chroot' else 'boot/grub/themes/codeswarm/'
        copy(base, prefix + 'theme.txt', 'config/branding/grub-theme.txt')
        copy(base, prefix + 'mark.png', 'brand/code-swarm-mark-dark.png')
        if base == 'includes.chroot':
            for font_name, font_bytes in generated_fonts:
                font_target = root / 'config' / base / (prefix + font_name)
                font_target.parent.mkdir(parents=True, exist_ok=True)
                font_target.write_bytes(font_bytes)
    put('includes.chroot', 'etc/default/grub.d/60-codeswarm.cfg', 'GRUB_DISTRIBUTOR="CodeSwarm OS"\nGRUB_THEME="/usr/share/grub/themes/codeswarm/theme.txt"\nGRUB_BACKGROUND=""\n')
    put('includes.chroot', 'usr/share/themes/CodeSwarm/gtk-2.0/gtkrc', gtkrc)
    copy('includes.chroot', 'usr/share/themes/CodeSwarm/gtk-3.0/gtk.css', 'config/branding/gtk.css')
    put('includes.chroot', 'etc/gtk-3.0/settings.ini', '[Settings]\ngtk-theme-name=CodeSwarm\ngtk-application-prefer-dark-theme=true\ngtk-font-name=DejaVu Sans 11\n')
    put('includes.chroot', 'etc/lightdm/lightdm-gtk-greeter.conf.d/60-code-swarm.conf', '''[greeter]
background=#202326
theme-name=CodeSwarm
font-name=DejaVu Sans 12
default-user-image=/usr/share/code-swarm/brand/code-swarm-mark-dark.png
indicators=~host;~session;~power
''')
    put('includes.chroot', 'usr/share/plymouth/themes/codeswarm/codeswarm.plymouth', """[Plymouth Theme]
Name=CodeSwarm OS
Description=CodeSwarm startup
ModuleName=script
[script]
ImageDir=/usr/share/plymouth/themes/codeswarm
ScriptFile=/usr/share/plymouth/themes/codeswarm/codeswarm.script
""")
    copy('includes.chroot', 'usr/share/plymouth/themes/codeswarm/mark.png', 'brand/code-swarm-mark-dark.png')
    put('includes.chroot', 'usr/share/plymouth/themes/codeswarm/codeswarm.script', """Window.SetBackgroundTopColor(0.125, 0.137, 0.149);
Window.SetBackgroundBottomColor(0.125, 0.137, 0.149);
logo.image = Image("mark.png");
logo.sprite = Sprite(logo.image);
logo.sprite.SetX(Window.GetWidth() / 2 - logo.image.GetWidth() / 2);
logo.sprite.SetY(Window.GetHeight() / 2 - logo.image.GetHeight() / 2 - 40);
label.image = Image.Text("CodeSwarm OS", 0.953, 0.945, 0.914);
label.sprite = Sprite(label.image);
label.sprite.SetX(Window.GetWidth() / 2 - label.image.GetWidth() / 2);
label.sprite.SetY(Window.GetHeight() / 2 + 90);
# Keep recovery, disk-unlock and other prompts visible. Only the bullet count
# is rendered for passwords; input and authentication remain Plymouth's job.
fun show_prompt(text) {
  global.prompt_image = Image.Text(text, 0.953, 0.945, 0.914);
  global.prompt_sprite = Sprite(global.prompt_image);
  global.prompt_sprite.SetX(Window.GetWidth() / 2 - global.prompt_image.GetWidth() / 2);
  global.prompt_sprite.SetY(Window.GetHeight() * 0.78);
}
fun password_prompt(text, count) {
  bullets = "";
  for (i = 0; i < count; i++) bullets += "*";
  show_prompt(text + "  " + bullets);
}
fun question_prompt(text, entry) { show_prompt(text + "  " + entry); }
fun normal() { global.prompt_sprite = NULL; }
Plymouth.SetDisplayPasswordFunction(password_prompt);
Plymouth.SetDisplayQuestionFunction(question_prompt);
Plymouth.SetDisplayNormalFunction(normal);
Plymouth.SetMessageFunction(show_prompt);
""")
    put('includes.chroot', 'etc/default/grub.d/61-codeswarm-splash.cfg', 'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\n')
    packages = root / 'config/package-lists/branding.list.chroot'
    packages.parent.mkdir(parents=True, exist_ok=True)
    packages.write_text('plymouth\nplymouth-themes\n')
    # Select the theme and regenerate initramfs inside the dedicated build chroot.
    put('hooks/live', '0970-codeswarm-branding.hook.chroot', '''#!/bin/sh
set -eu
mkdir -p /etc/skel/.config/gtk-3.0
cp /etc/gtk-3.0/settings.ini /etc/skel/.config/gtk-3.0/settings.ini
plymouth-set-default-theme codeswarm
update-initramfs -u -k all
''', 0o755)

if __name__ == '__main__':
    configure(Path('/work'), Path('/work/build'))
