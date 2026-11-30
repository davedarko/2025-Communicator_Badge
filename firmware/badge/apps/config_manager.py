"""Manage badge config file."""

import lvgl
import struct
from apps.base_app import BaseApp

from net.net import register_receiver, send, BROADCAST_ADDRESS
from net.protocols import NetworkFrame, Protocol
from ui import styles
from ui.page import Page

CONFIG_OVERRIDE = Protocol(port=4, name="CONFIG_OVERRIDE", structdef="!128s20s80s")

# Rows drawn at once. The window follows the cursor, so Down always reveals
# the next entry instead of relying on the table scroller (which never moved).
VISIBLE_ROWS = 5
ROW_HEIGHT = 18
VALUE_X = 168

# Display names for a key's first word. The stored keys stay as they are.
GROUP_LABELS = {
    "alias": "user",
    "nametag": "user",
}

# First path segment of the key. "radio_tx_power" -> "radio".
# alias and nametag share the "user" group.
def group_name(key):
    head, sep, _tail = key.partition("_")
    head = head if sep else key
    return GROUP_LABELS.get(head, head)


def item_label(key):
    head, sep, tail = key.partition("_")
    return tail if sep else head


class ConfigManager(BaseApp):
    """View and edit badge config file, grouped by the first keyword."""

    def __init__(self, name: str, badge):
        super().__init__(name, badge)
        self.foreground_sleep_ms = 100
        self.background_sleep_ms = 100
        self.config = []
        self._reload_config()
        self.open_group = None
        self.group_cursor = 0
        self.item_cursor = 0
        self.edit_active = False
        self.edit_key = None
        self._row_widgets = []
        self.page = None

    def _override_config_value(self, message: NetworkFrame):
        signature, key, value = message.payload
        kv_bytes = key + value
        signed = self.badge.crypto.verify(kv_bytes, signature)
        print(f"Got config override message: {key}:{value} Signed: {signed}")
        if not signed:
            return
        key_stripped = key.strip(b"\0").decode()
        val_stripped = value.strip(b"\0")
        self.badge.config.set(key_stripped, val_stripped)
        self.badge.config.flush()
        self._reload_config()

    def _send_override(self, key, value):
        kv_bytes = struct.pack("!20s80s", key, value)
        signature = self.badge.crypto.sign(kv_bytes)
        check = self.badge.crypto.verify(kv_bytes, signature)
        print(f"Sending signed message: {key}:{value} Sig-okay: {check}")
        if check:
            send(
                NetworkFrame().set_fields(
                    protocol=CONFIG_OVERRIDE,
                    destination=BROADCAST_ADDRESS,
                    ttl=15,
                    payload=(signature, key, value),
                )
            )

    def start(self):
        register_receiver(CONFIG_OVERRIDE, self._override_config_value)
        return super().start()

    def _reload_config(self):
        self.config = [
            (key.decode(), value.decode())
            for key, value in self.badge.config.db.items()
        ]
        self.config.sort()

    def _grouped(self):
        groups = {}
        for key, value in self.config:
            groups.setdefault(group_name(key), []).append((key, value))
        for items in groups.values():
            items.sort(key=lambda kv: kv[0])
        return groups

    def _rows(self):
        """Visible model: (label, value, kind, payload).

        kind is "group", "color", or "value". payload is the group name or key.
        """
        groups = self._grouped()
        if self.open_group is None:
            rows = []
            for name in sorted(groups):
                rows.append((name, "{} >".format(len(groups[name])), "group", name))
            return rows
        rows = []
        for key, value in groups.get(self.open_group, []):
            kind = "color" if key == "theme_color" else "value"
            rows.append((item_label(key), value, kind, key))
        return rows

    def _cursor(self):
        if self.open_group is None:
            return self.group_cursor
        return self.item_cursor

    def _set_cursor(self, pos, count):
        if count <= 0:
            pos = 0
        else:
            pos = max(0, min(count - 1, pos))
        if self.open_group is None:
            self.group_cursor = pos
        else:
            self.item_cursor = pos

    def _set_value(self, key, value):
        self.config = [(k, value if k == key else v) for k, v in self.config]

    def _value_of(self, key):
        for k, v in self.config:
            if k == key:
                return v
        return ""

    def run_foreground(self):
        if self.badge.keyboard.f5():
            if self.edit_active:
                self._commit_edit()
            self.switch_to_background()
            return
        if self.edit_active:
            self._run_edit()
            return

        key = self.badge.keyboard.read_key()
        rows = self._rows()
        step = VISIBLE_ROWS if self.badge.keyboard.shift_pressed else 1
        moved = False
        if key == self.badge.keyboard.UP or self.badge.keyboard.f3():
            self._set_cursor(self._cursor() - step, len(rows))
            moved = True
        elif key == self.badge.keyboard.DOWN or self.badge.keyboard.f4():
            self._set_cursor(self._cursor() + step, len(rows))
            moved = True
        elif key == self.badge.keyboard.ENTER or self.badge.keyboard.f1():
            self._activate()
            return
        elif self.open_group is not None and (
            self.badge.keyboard.f2() or key == self.badge.keyboard.LEFT
        ):
            self._close_group()
            return
        if moved:
            self._draw_rows()
            self._refresh_chrome()

    def _activate(self):
        rows = self._rows()
        if not rows:
            return
        label, value, kind, payload = rows[self._cursor()]
        if kind == "group":
            self.open_group = payload
            self.item_cursor = 0
            self._draw_rows()
            self._refresh_chrome()
            return
        if kind == "color":
            self._cycle_color()
            return
        self.edit_key = payload
        self.page.create_text_box(value, one_line=True)
        self.edit_active = True
        self.page.infobar_right.set_text("F1 / Enter sets")

    def _cycle_color(self):
        current = self._value_of("theme_color").strip()
        names = styles.THEME_NAMES
        try:
            nxt = names[(names.index(current) + 1) % len(names)]
        except ValueError:
            nxt = styles.DEFAULT_THEME
        self._set_value("theme_color", nxt)
        styles.apply_theme(nxt)
        # Rules and the selection bar copy the color at build time.
        self._build_screen()

    def _run_edit(self):
        key, text = self.page.text_box_type(self.badge.keyboard)
        if self.edit_key == "alias":
            self.page.infobar_right.set_text(f"{len(text)}/10  F1 to set")
        if self.badge.keyboard.escape_pressed:
            self.page.close_text_box()
            self.edit_active = False
            self.edit_key = None
            self._refresh_chrome()
            return
        if key == self.badge.keyboard.ENTER or self.badge.keyboard.f1():
            self._commit_edit()

    def _commit_edit(self):
        if not self.edit_active:
            return
        new_value = self.page.close_text_box()
        if self.edit_key == "alias":
            new_value = new_value[:10]
        if self.edit_key == "theme_color":
            new_value = new_value.strip()
            if new_value not in styles.THEMES:
                new_value = styles.DEFAULT_THEME
            styles.apply_theme(new_value)
        self._set_value(self.edit_key, new_value)
        self.edit_active = False
        self.edit_key = None
        self._build_screen()

    def _close_group(self):
        self.open_group = None
        self._draw_rows()
        self._refresh_chrome()

    def _clear_rows(self):
        for widget in self._row_widgets:
            widget.delete()
        self._row_widgets = []

    def _draw_rows(self):
        self._clear_rows()
        if not self.page or not self.page.content:
            return
        rows = self._rows()
        count = len(rows)
        self._set_cursor(self._cursor(), count)
        if count == 0:
            empty = lvgl.label(self.page.content)
            empty.add_style(styles.content_style, 0)
            empty.align(lvgl.ALIGN.TOP_LEFT, 8, 4)
            empty.set_text("(empty)")
            self._row_widgets.append(empty)
            return

        cursor = self._cursor()
        start = 0
        if count > VISIBLE_ROWS:
            start = max(0, cursor - VISIBLE_ROWS // 2)
            start = min(start, count - VISIBLE_ROWS)
        end = min(start + VISIBLE_ROWS, count)

        y = 1
        for i in range(start, end):
            label, value, _kind, _payload = rows[i]
            self._row_widgets.append(
                self._make_row(y, label, value, i == cursor)
            )
            y += ROW_HEIGHT

    def _clip(self, text, limit):
        text = str(text).replace("\n", " ")
        if len(text) > limit:
            return text[: limit - 3] + "..."
        return text

    def _make_row(self, y, label, value, selected):
        row = lvgl.obj(self.page.content)
        row.set_width(lvgl.pct(100))
        row.set_height(ROW_HEIGHT)
        row.set_style_radius(0, 0)
        row.set_style_border_width(0, 0)
        row.set_style_pad_all(0, 0)
        row.set_style_bg_opa(255, 0)
        row.set_scrollbar_mode(0)
        if selected:
            bg = styles.accent_color
            fg = styles.accent_fg
        else:
            bg = styles.lcd_color_bg
            fg = styles.lcd_color_fg
        row.set_style_bg_color(bg, 0)
        row.set_style_text_color(fg, 0)
        row.align(lvgl.ALIGN.TOP_LEFT, 0, y)

        left = lvgl.label(row)
        left.set_style_text_color(fg, 0)
        left.set_text(self._clip(label, 18))
        left.align(lvgl.ALIGN.LEFT_MID, 8, 0)

        right = lvgl.label(row)
        right.set_style_text_color(fg, 0)
        right.set_text(self._clip(value, 32))
        right.align(lvgl.ALIGN.LEFT_MID, VALUE_X, 0)

        rule = lvgl.obj(row)
        rule.set_width(lvgl.pct(100))
        rule.set_height(1)
        rule.set_style_bg_color(styles.line_color, 0)
        rule.set_style_bg_opa(255, 0)
        rule.set_style_border_width(0, 0)
        rule.set_style_pad_all(0, 0)
        rule.set_style_radius(0, 0)
        rule.set_scrollbar_mode(0)
        rule.align(lvgl.ALIGN.BOTTOM_MID, 0, 0)
        return row

    def _refresh_chrome(self):
        if not self.page:
            return
        rows = self._rows()
        on_color = False
        if rows and self.open_group is not None:
            _label, _value, kind, _payload = rows[self._cursor()]
            on_color = kind == "color"
        if self.open_group is None:
            self.page.infobar_left.set_text("Config")
            self.page.infobar_right.set_text("Open a group")
            self.page.set_menubar_button_label(0, "Open")
            self.page.set_menubar_button_label(1, "")
        else:
            self.page.infobar_left.set_text(self.open_group)
            if on_color:
                self.page.infobar_right.set_text("F1 next color")
                self.page.set_menubar_button_label(0, "Next")
            else:
                self.page.infobar_right.set_text("Home saves")
                self.page.set_menubar_button_label(0, "Edit")
            self.page.set_menubar_button_label(1, "Back")

    def _build_screen(self):
        self._row_widgets = []
        self.page = Page()
        title = "Config" if self.open_group is None else self.open_group
        self.page.create_infobar((title, ""))
        self.page.create_content()
        self._draw_rows()
        self.page.create_menubar(["Open", "", "Up", "Down", "Home"])
        self._refresh_chrome()
        self.page.replace_screen()

    def switch_to_foreground(self):
        self._reload_config()
        self.edit_active = False
        self.edit_key = None
        if self.open_group is not None and self.open_group not in self._grouped():
            self.open_group = None
        self._build_screen()
        super().switch_to_foreground()

    def switch_to_background(self):
        """Save configs to flash and go back to main menu"""
        for key, value in self.config:
            self.badge.config.set(key, value.encode())
        self.badge.config.flush()
        # Theme is read again on the next boot; apply it now so Home matches.
        styles.apply_theme(self._value_of("theme_color").strip() or styles.DEFAULT_THEME)
        self.page = None
        self._row_widgets = []
        super().switch_to_background()
