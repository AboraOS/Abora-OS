#!/usr/bin/env python3
"""Abora Welcome — GUI first-steps and update-check app for Abora OS."""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw, Gdk, GLib

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

def _resolve_logo_path() -> str:
    """Installed systems always have /etc/abora/Abora-LOGO.png; a dev
    checkout doesn't, so fall back to the repo-relative asset (works when
    run via `make test-welcome` from the repo root) before giving up."""
    if os.environ.get('ABORA_LOGO'):
        return os.environ['ABORA_LOGO']
    for candidate in (
        '/etc/abora/Abora-LOGO.png',
        Path(__file__).resolve().parent.parent / 'assets' / 'Abora-LOGO.png',
    ):
        if Path(candidate).exists():
            return str(candidate)
    return '/etc/abora/Abora-LOGO.png'


LOGO_FILE      = _resolve_logo_path()
UPDATE_SCRIPT  = os.environ.get('ABORA_UPDATE_SCRIPT', '/etc/abora/update.sh')
GAMING_WELCOME_COMMAND = os.environ.get('ABORA_GAMING_WELCOME_GUI', 'abora-gaming-welcome-gui')
CONFIG_PATH    = Path(os.environ.get('ABORA_SYSTEM_CONFIG', '/etc/nixos')) / 'abora-local.nix'
CHANNEL_FILE   = Path(os.environ.get('ABORA_SYSTEM_CONFIG', '/etc/nixos')) / 'abora' / 'channel'
SEEN_MARKER    = Path.home() / '.cache' / 'abora' / 'welcome-seen'
CONFIG_DIR     = Path.home() / '.config' / 'abora'
WELCOME_CONFIG = CONFIG_DIR / 'welcome.conf'


def show_on_startup() -> bool:
    if WELCOME_CONFIG.exists():
        for line in WELCOME_CONFIG.read_text(errors='replace').splitlines():
            if line.strip() == 'show_on_startup=false':
                return False
    return not SEEN_MARKER.exists()


def set_show_on_startup(enabled: bool):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    WELCOME_CONFIG.write_text(f'show_on_startup={str(enabled).lower()}\n')
    SEEN_MARKER.parent.mkdir(parents=True, exist_ok=True)
    if enabled:
        try:
            SEEN_MARKER.unlink()
        except FileNotFoundError:
            pass
    else:
        SEEN_MARKER.touch()


def sudo_prefix() -> list[str]:
    """This runs from a GUI session on an installed system, not a terminal
    with a real tty, so pkexec (its own native polkit auth dialog) is tried
    first; sudo is only usable here if the system has an askpass helper
    configured, which most installed systems won't."""
    if shutil.which('pkexec'):
        return ['pkexec']
    for sudo in ('/run/wrappers/bin/sudo', 'sudo'):
        if shutil.which(sudo):
            return [sudo, '-A', '--']
    return ['pkexec']


def read_local_setting(key: str) -> str:
    """Mirrors abora-welcome.py/abora-config.sh's own readers so
    the GUI shows the exact same values the CLI tools do, without needing
    to shell out just to read a value."""
    if not CONFIG_PATH.exists():
        return ''
    pattern = re.compile(r'^\s*abora\.' + re.escape(key) + r'\s*=\s*"([^"]*)"', re.MULTILINE)
    match = pattern.search(CONFIG_PATH.read_text(errors='replace'))
    return match.group(1) if match else ''


def read_local_bool(key: str, default: bool = False) -> bool:
    if not CONFIG_PATH.exists():
        return default
    pattern = re.compile(r'^\s*abora\.' + re.escape(key) + r'\s*=\s*(true|false)', re.MULTILINE)
    match = pattern.search(CONFIG_PATH.read_text(errors='replace'))
    if not match:
        return default
    return match.group(1) == 'true'


def read_channel() -> str:
    if CHANNEL_FILE.exists():
        return CHANNEL_FILE.read_text().strip() or os.environ.get('ABORA_DEFAULT_CHANNEL', 'edge')
    return os.environ.get('ABORA_DEFAULT_CHANNEL', 'edge')


def flathub_configured() -> bool:
    if not shutil.which('flatpak'):
        return False
    try:
        out = subprocess.run(
            ['flatpak', 'remotes', '--system'],
            capture_output=True, text=True, timeout=5,
        ).stdout
        return any(line.split()[0] == 'flathub' for line in out.splitlines() if line.split())
    except Exception:
        return False


def find_terminal_launcher() -> list[str] | None:
    """Best-effort terminal discovery so quick-action buttons (Doctor,
    Recovery, ...) can open the existing TUI tools people already know,
    instead of reimplementing each one as a GUI dialog."""
    term = os.environ.get('TERMINAL')
    candidates = [term] if term else []
    candidates += ['konsole', 'ptyxis', 'gnome-terminal', 'kitty', 'foot', 'alacritty', 'xterm']
    for candidate in candidates:
        if candidate and shutil.which(candidate):
            if candidate in ('gnome-terminal', 'ptyxis'):
                return [candidate, '--']
            return [candidate, '-e']
    return None


def run_in_terminal(command: list[str]):
    launcher = find_terminal_launcher()
    if launcher is None:
        subprocess.Popen(command)
        return
    subprocess.Popen(launcher + command)


def run_in_terminal_and_wait(command: str):
    """For the tour's "Try it" buttons: run a command in a terminal and keep
    the window open afterwards, so its output can be read."""
    run_in_terminal(['bash', '-c', command + '; printf "\\nPress Enter to close. "; read -r _'])


# The Get Started tour, one page each: (icon, title, text, commands).
# Each command is (command, what it does, whether "Try it" may run it).
# Only commands that change nothing get a "Try it" button.
TOUR = [
    ('emblem-system-symbolic', 'Your whole system is one recipe',
     'Abora is built on NixOS. Instead of changing your system piece by piece, '
     'everything about it (apps, settings, desktop, services) is written down in '
     'one configuration in /etc/nixos. Abora builds your system from that recipe.\n\n'
     'Change the recipe, rebuild, and you get a new version of your system. '
     'The old version is kept.',
     []),
    ('utilities-terminal-symbolic', 'Meet anix',
     'anix is Abora\'s helper for that recipe. You don\'t need to learn the Nix '
     'language to use it: anix writes the settings for you, builds the system, '
     'and keeps track of what changed.',
     [('anix gui', 'Menus for everything anix does', True),
      ('anix status', 'What your system is running right now', True),
      ('anix learn', 'A short cheat sheet of the commands', True)]),
    ('preferences-other-symbolic', 'Changing settings',
     'Simple settings live in anix.nix. Change them with anix, then apply: '
     'Abora builds the new system and switches to it.',
     [('anix set hostname my-pc', 'Change a setting (also timezone, keyboard, desktop, wallpaper)', False),
      ('anix enable bluetooth', 'Turn a feature on (or off with anix disable)', False),
      ('anix apply', 'Build and switch to your changes', False)]),
    ('system-software-install-symbolic', 'Installing apps',
     'There are a few ways to get an app, from quick to permanent.',
     [('grab firefox', 'Quickest: finds the app in Nix, Flatpak or Snap and installs it', False),
      ('anix package install hello', 'Just for you, right away, no rebuild', False),
      ('anix package add hello', 'For the whole system, permanently (arrives with anix apply)', False)]),
    ('document-save-symbolic', 'Snapshots and undo',
     'Every rebuild is a new generation, and the old ones stay on the boot menu. '
     'If an update or a change breaks something, restart and pick an older '
     'entry, or roll back from here.\n\n'
     'anix can also save snapshots of your configuration itself, so you can '
     'see what changed and go back.',
     [('anix save "before trying things"', 'Save a snapshot of your configuration', False),
      ('anix generations', 'List the system versions you can go back to', True),
      ('anix rollback nix', 'Go back to the previous version', False)]),
    ('help-browser-symbolic', 'When something goes wrong',
     'Start with the doctor: it checks your system and explains what it finds. '
     'If you need help from someone, the support report collects what they need '
     '(with private details removed).',
     [('anix doctor', 'Check your system and explain any problems', True),
      ('abora recovery', 'Rollback and repair tools', False),
      ('abora support-report', 'A report to share when asking for help', False)]),
    ('emblem-default-symbolic', 'Keep going',
     'You\'re ready. Keep Abora up to date from the Home tab or with abora update. '
     'If you\'re curious about what\'s behind the recipe, the Learn Nix course '
     'teaches the basics in six short lessons.',
     [('abora update', 'Update Abora OS', False),
      ('abora-learn', 'Open the Learn Nix / NixOS course', True)]),
]


def logo_widget(size: int = 64) -> Gtk.Widget:
    if Path(LOGO_FILE).exists():
        img = Gtk.Image.new_from_file(LOGO_FILE)
        img.set_pixel_size(size)
        return img
    badge = Gtk.Label(label='A')
    badge.add_css_class('title-1')
    badge.set_size_request(size, size)
    return badge


class WelcomeWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'AboraWelcomeWindow'

    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title='Welcome to Abora OS',
                          default_width=560, default_height=680)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        self._update_available: str | None = None
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────
    def _tab_page(self) -> tuple[Gtk.Box, Adw.Clamp]:
        """A scrollable, clamped-width vertical box -- the same shell every
        tab page uses, so each tab only has to build its own content."""
        scroller = Gtk.ScrolledWindow(vexpand=True)
        page = Adw.Clamp(maximum_size=520)
        scroller.set_child(page)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=24, margin_bottom=24, margin_start=12, margin_end=12)
        page.set_child(box)
        return box, scroller

    def _build_ui(self):
        toolbar = Adw.ToolbarView()
        self.set_content(toolbar)

        hb = Adw.HeaderBar()
        hb.pack_start(logo_widget(24))
        toolbar.add_top_bar(hb)

        self._stack = Adw.ViewStack()
        toolbar.set_content(self._stack)

        # A bottom tab bar (not the header bar) is the idiomatic libadwaita
        # pattern for a narrow single-window app like this -- it stays
        # usable at the window's default 560px width, where a header-bar
        # switcher would get cramped, and its left-to-right icon+label tabs
        # are the most approachable navigation for a first-run "welcome"
        # audience.
        switcher_bar = Adw.ViewSwitcherBar()
        switcher_bar.set_stack(self._stack)
        switcher_bar.set_reveal(True)
        toolbar.add_bottom_bar(switcher_bar)

        self._stack.add_titled_with_icon(self._build_home_tab(), 'home', 'Home', 'user-home-symbolic')
        self._stack.add_titled_with_icon(self._build_tour_tab(), 'tour', 'Get Started', 'starred-symbolic')
        self._stack.add_titled_with_icon(self._build_system_tab(), 'system', 'System', 'preferences-system-symbolic')

        self.connect('close-request', self._on_close)
        GLib.idle_add(self._check_for_updates)

    def _build_home_tab(self) -> Gtk.Widget:
        box, scroller = self._tab_page()

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER)
        header.append(logo_widget(72))
        title = Gtk.Label(label='Welcome to Abora OS')
        title.add_css_class('title-1')
        header.append(title)
        subtitle = Gtk.Label(label='New here? The tour shows how Abora works and the few commands worth knowing.',
                             wrap=True, justify=Gtk.Justification.CENTER)
        subtitle.add_css_class('dim-label')
        header.append(subtitle)
        tour = Gtk.Button(label='Take the Tour', halign=Gtk.Align.CENTER, margin_top=8)
        tour.add_css_class('suggested-action')
        tour.add_css_class('pill')
        tour.connect('clicked', lambda *_: self._stack.set_visible_child_name('tour'))
        header.append(tour)
        box.append(header)

        self._startup_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self._startup_switch.set_active(show_on_startup())
        self._startup_switch.connect('notify::active', self._on_startup_toggled)
        startup_group = Adw.PreferencesGroup()
        box.append(startup_group)
        startup_row = Adw.ActionRow(title='Show on startup',
                                    subtitle='Open this welcome screen when you sign in')
        startup_row.add_suffix(self._startup_switch)
        startup_row.set_activatable_widget(self._startup_switch)
        startup_group.add(startup_row)

        # Updates card
        update_group = Adw.PreferencesGroup(title='Updates')
        box.append(update_group)
        self._update_row = Adw.ActionRow(title='Checking for updates…')
        self._update_spinner = Gtk.Spinner(spinning=True)
        self._update_row.add_suffix(self._update_spinner)
        update_group.add(self._update_row)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
        self._check_btn = Gtk.Button(label='Check Again')
        self._check_btn.connect('clicked', lambda *_: self._check_for_updates())
        self._update_btn = Gtk.Button(label='Update Now')
        self._update_btn.add_css_class('suggested-action')
        self._update_btn.set_sensitive(False)
        self._update_btn.connect('clicked', lambda *_: self._start_update())
        button_row.append(self._check_btn)
        button_row.append(self._update_btn)
        box.append(button_row)

        return scroller

    def _build_tour_tab(self) -> Gtk.Widget:
        """The Get Started tour: one page per idea, swiped or stepped through
        with Back and Next, with dots showing where you are."""
        self._carousel = Adw.Carousel(vexpand=True, allow_scroll_wheel=False)
        for icon, title, text, commands in TOUR:
            self._carousel.append(self._tour_page(icon, title, text, commands))

        dots = Adw.CarouselIndicatorDots(carousel=self._carousel)
        self._tour_back = Gtk.Button(label='Back')
        self._tour_back.connect('clicked', lambda *_: self._tour_step(-1))
        self._tour_next = Gtk.Button(label='Next')
        self._tour_next.add_css_class('suggested-action')
        self._tour_next.connect('clicked', lambda *_: self._tour_step(1))
        nav = Gtk.CenterBox(margin_top=6, margin_bottom=12, margin_start=12, margin_end=12)
        nav.set_start_widget(self._tour_back)
        nav.set_center_widget(dots)
        nav.set_end_widget(self._tour_next)
        self._carousel.connect('page-changed', lambda *_: self._tour_update_buttons())
        self._tour_update_buttons()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self._carousel)
        box.append(nav)
        return box

    def _tour_page(self, icon: str, title: str, text: str, commands) -> Gtk.Widget:
        box, scroller = self._tab_page()
        scroller.set_hexpand(True)
        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        image = Gtk.Image.new_from_icon_name(icon)
        image.set_pixel_size(56)
        image.add_css_class('accent')
        header.append(image)
        heading = Gtk.Label(label=title, wrap=True, justify=Gtk.Justification.CENTER)
        heading.add_css_class('title-2')
        header.append(heading)
        body = Gtk.Label(label=text, wrap=True, xalign=0)
        header.append(body)
        box.append(header)
        if commands:
            group = Adw.PreferencesGroup(title='Try these')
            for command, what, safe in commands:
                group.add(self._command_row(command, what, safe))
            box.append(group)
        return scroller

    def _command_row(self, command: str, what: str, safe: bool) -> Gtk.Widget:
        row = Adw.ActionRow(title='<tt>' + GLib.markup_escape_text(command) + '</tt>',
                            subtitle=GLib.markup_escape_text(what))
        copy = Gtk.Button(icon_name='edit-copy-symbolic', valign=Gtk.Align.CENTER, tooltip_text='Copy')
        copy.add_css_class('flat')
        copy.connect('clicked', lambda *_: self._copy(command))
        row.add_suffix(copy)
        if safe:
            run = Gtk.Button(label='Try it', valign=Gtk.Align.CENTER)
            run.connect('clicked', lambda *_: run_in_terminal_and_wait(command))
            row.add_suffix(run)
        return row

    def _copy(self, text: str):
        clipboard = self.get_display().get_clipboard() if self.get_display() else Gdk.Display.get_default().get_clipboard()
        clipboard.set_content(Gdk.ContentProvider.new_for_value(text))

    def _tour_step(self, delta: int):
        index = round(self._carousel.get_position()) + delta
        if index >= self._carousel.get_n_pages():
            self._stack.set_visible_child_name('home')
            return
        index = max(0, index)
        self._carousel.scroll_to(self._carousel.get_nth_page(index), True)

    def _tour_update_buttons(self):
        index = round(self._carousel.get_position())
        last = index >= self._carousel.get_n_pages() - 1
        self._tour_back.set_sensitive(index > 0)
        self._tour_next.set_label('Done' if last else 'Next')

    def _build_system_tab(self) -> Gtk.Widget:
        box, scroller = self._tab_page()

        gaming_enabled = read_local_bool('gaming.enable')
        status_group = Adw.PreferencesGroup(title='System')
        box.append(status_group)
        self._row_desktop  = Adw.ActionRow(title='Desktop', subtitle=read_local_setting('desktop') or 'unknown')
        self._row_wallpaper = Adw.ActionRow(title='Wallpaper', subtitle=read_local_setting('wallpaper') or 'unknown')
        self._row_gaming   = Adw.ActionRow(title='Gaming', subtitle='enabled' if gaming_enabled else 'off')
        self._row_channel  = Adw.ActionRow(title='Update channel', subtitle=read_channel())
        self._row_flathub  = Adw.ActionRow(title='Flathub', subtitle='configured' if flathub_configured() else 'not configured')
        for row in (self._row_desktop, self._row_wallpaper, self._row_gaming, self._row_channel, self._row_flathub):
            status_group.add(row)

        actions_group = Adw.PreferencesGroup(title='Quick Actions')
        box.append(actions_group)
        actions = [
            ('System Doctor', 'Check system health', ['abora', 'doctor']),
            ('App Manager', 'Install or remove applications', ['abora', 'apps']),
            ('Gaming Setup', 'Check or enable Steam and gaming helpers', ['abora', 'gaming', 'status']),
            ('First ANIX Snapshot', 'Save a restore point now', ['anix', 'save', 'anix: first Abora snapshot']),
            ('Switch Desktop', 'Change your desktop environment', ['abora', 'desktop', 'list']),
            ('Recovery Tools', 'Rollback and repair options', ['abora', 'recovery']),
        ]
        self._add_action_rows(actions_group, actions)

        # Abora Welcome tells you about your system in general; Abora Gaming
        # Welcome is its own separate app for games specifically (library,
        # Steam sign-in, installing a game) -- this is just a hand-off
        # button between the two, not a merge of the two experiences.
        if gaming_enabled:
            gaming_group = Adw.PreferencesGroup()
            box.append(gaming_group)
            gaming_row = Adw.ActionRow(
                title='Abora Gaming Welcome', subtitle='Your library, signing into Steam, and installing games',
                activatable=True)
            gaming_row.set_icon_name('input-gaming-symbolic')
            gaming_row.connect('activated', lambda *_: self._open_gaming_welcome())
            gaming_group.add(gaming_row)

        return scroller

    def _open_gaming_welcome(self):
        command = GAMING_WELCOME_COMMAND
        if command == 'abora-gaming-welcome-gui':
            command = shutil.which(command) or command
        try:
            subprocess.Popen([command])
        except Exception:
            fallback = '/etc/abora/gaming-welcome-gui.py'
            try:
                if Path(fallback).exists():
                    subprocess.Popen(['python3', fallback])
                    return
            except Exception:
                pass
            run_in_terminal(['abora', 'gaming', 'status'])

    def _add_action_rows(self, group: Adw.PreferencesGroup, actions: list[tuple[str, str, list[str]]]):
        for label, subtitle, command in actions:
            row = Adw.ActionRow(title=label, subtitle=subtitle, activatable=True)
            row.set_icon_name('go-next-symbolic')
            row.connect('activated', lambda _row, cmd=command: run_in_terminal(cmd))
            group.add(row)

    # ── Update checking ──────────────────────────────────────────────────
    def _check_for_updates(self):
        self._update_row.set_title('Checking for updates…')
        self._update_spinner.set_visible(True)
        self._update_spinner.start()
        self._check_btn.set_sensitive(False)
        self._update_btn.set_sensitive(False)
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self):
        try:
            result = subprocess.run(
                [UPDATE_SCRIPT, '--check'],
                capture_output=True, text=True, timeout=30,
                env={**os.environ, 'ABORA_UPDATE_COMMAND': 'abora-update'},
            )
            available_ref = None
            for line in result.stdout.splitlines():
                if line.startswith('ABORA_UPDATE_AVAILABLE\t'):
                    parts = line.split('\t')
                    available_ref = parts[2] if len(parts) > 2 else None
            # Exit code 10 means "update available" (not a failure); 0 means
            # up to date. Anything else is a real check failure -- e.g. an
            # unresolvable channel -- and must not be reported as "up to
            # date" just because no ABORA_UPDATE_AVAILABLE line was printed.
            if result.returncode not in (0, 10):
                error = result.stderr.strip()[-800:] or f'abora-update exited with status {result.returncode}'
                GLib.idle_add(self._on_check_done, None, error)
                return
            GLib.idle_add(self._on_check_done, available_ref, None)
        except Exception as exc:
            GLib.idle_add(self._on_check_done, None, str(exc))

    def _on_check_done(self, available_ref: str | None, error: str | None):
        self._update_spinner.stop()
        self._update_spinner.set_visible(False)
        self._check_btn.set_sensitive(True)
        if error:
            self._update_row.set_title('Could not check for updates')
            self._update_row.set_subtitle(error)
        elif available_ref == 'edge':
            # Edge is a moving branch, not a version: the updater can't tell
            # whether this system already has its newest build.
            self._update_available = available_ref
            self._update_row.set_title("You're on the edge channel")
            self._update_row.set_subtitle('Edge gets new test builds often. "Update Now" installs the newest one.')
            self._update_btn.set_sensitive(True)
        elif available_ref:
            self._update_available = available_ref
            self._update_row.set_title(f'Update available: {available_ref}')
            self._update_row.set_subtitle('Click "Update Now" to install it.')
            self._update_btn.set_sensitive(True)
        else:
            self._update_available = None
            self._update_row.set_title("You're up to date")
            self._update_row.set_subtitle('')
        return False

    def _start_update(self):
        self._update_btn.set_sensitive(False)
        self._check_btn.set_sensitive(False)
        self._update_row.set_title('Updating Abora OS…')
        self._update_row.set_subtitle('This can take a few minutes. Don\'t turn off your computer.')
        self._update_spinner.set_visible(True)
        self._update_spinner.start()
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        try:
            # pkexec/sudo don't reliably pass through the calling process's
            # environment, so anything abora-update.sh reads from the
            # environment has to ride inside the escalated command itself
            # (via `env`), not subprocess.run's own env= kwarg -- otherwise
            # a customized ABORA_SYSTEM_CONFIG would silently fall back to
            # the script's own default (/etc/nixos) once escalated.
            config_dir = os.environ.get('ABORA_SYSTEM_CONFIG', '/etc/nixos')
            command = sudo_prefix() + [
                'env', 'ABORA_UPDATE_COMMAND=abora-update', f'ABORA_SYSTEM_CONFIG={config_dir}',
                UPDATE_SCRIPT,
            ]
            proc = subprocess.run(command, capture_output=True, text=True, timeout=1800)
            GLib.idle_add(self._on_update_done, proc.returncode == 0, proc.stderr[-800:] if proc.returncode else '')
        except Exception as exc:
            GLib.idle_add(self._on_update_done, False, str(exc))

    def _on_update_done(self, ok: bool, message: str):
        self._update_spinner.stop()
        self._update_spinner.set_visible(False)
        self._check_btn.set_sensitive(True)
        if ok:
            self._update_row.set_title('Update complete')
            self._update_row.set_subtitle('Restart to finish applying the update.')
        else:
            self._update_row.set_title('Update failed')
            self._update_row.set_subtitle(message or 'See the terminal for details.')
            self._update_btn.set_sensitive(True)
        return False

    def _on_close(self, *_args):
        try:
            if not self._startup_switch.get_active():
                set_show_on_startup(False)
        except Exception:
            pass
        return False

    def _on_startup_toggled(self, switch: Gtk.Switch, *_args):
        try:
            set_show_on_startup(switch.get_active())
        except Exception:
            pass


class WelcomeApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.aboraos.Welcome')

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = WelcomeWindow(self)
        win.present()


def main():
    app = WelcomeApp()
    app.run()


if __name__ == '__main__':
    main()
