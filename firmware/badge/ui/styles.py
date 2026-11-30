import lvgl

# Active palette. apply_theme() rewrites these and the shared styles.
lcd_color_bg      = lvgl.color_hex(0x000000)
lcd_color_fg      = lvgl.color_hex(0xffffff)
lcd_color_fg_dark = lvgl.color_hex(0xffffff)
line_color        = lvgl.color_hex(0xe10600)
accent_color      = lvgl.color_hex(0xb00000)
accent_fg         = lvgl.color_hex(0xffffff)

hackaday_grey   = lvgl.color_hex(0x1a1a1a)
hackaday_yellow = lvgl.color_hex(0xe39810) ## adjusted for screen gamma
hackaday_white  = lvgl.color_hex(0xffffff)

# Named looks. "black" is the default: black field, white type, red rules.
THEMES = {
    "black": {
        "bg": 0x000000,
        "fg": 0xFFFFFF,
        "fg_dark": 0xFFFFFF,
        "menu_bg": 0x000000,
        "menu_fg": 0xFFFFFF,
        "line": 0xE10600,
        "accent": 0xB00000,
        "accent_fg": 0xFFFFFF,
    },
    "green": {
        "bg": 0xABC5A0,
        "fg": 0x292B29,
        "fg_dark": 0x080908,
        "menu_bg": 0x292B29,
        "menu_fg": 0xABC5A0,
        "line": 0x292B29,
        "accent": 0x292B29,
        "accent_fg": 0xABC5A0,
    },
}
THEME_NAMES = ("black", "green")
DEFAULT_THEME = "black"

# Built-in Montserrat is ASCII-only. load_text_fonts() replaces these with a
# Latin-1 Montserrat once the display (and LVGL) is up.
font_12 = lvgl.font_montserrat_12
font_14 = lvgl.font_montserrat_14
font_16 = lvgl.font_montserrat_16
_font_bytes = None

base_style = lvgl.style_t()
base_style.init()
base_style.set_text_font(font_12)
base_style.set_bg_color(lcd_color_bg)
base_style.set_text_color(lcd_color_fg)
base_style.set_radius(0)
base_style.set_border_width(0)
base_style.set_pad_all(0)

content_style = lvgl.style_t()
content_style.init()
content_style.set_text_font(font_12)
content_style.set_bg_color(lcd_color_bg)
content_style.set_text_color(lcd_color_fg)
content_style.set_radius(0)
content_style.set_border_width(0)
content_style.set_pad_all(0)

menubar_style = lvgl.style_t()
menubar_style.init()
menubar_style.set_text_font(font_16)
menubar_style.set_bg_color(lcd_color_bg)
menubar_style.set_text_color(lcd_color_fg)
menubar_style.set_radius(0)
menubar_style.set_border_width(0)
menubar_style.set_pad_all(0)

infobar_style = lvgl.style_t()
infobar_style.init()
infobar_style.set_text_font(font_14)
infobar_style.set_bg_color(lcd_color_bg)
infobar_style.set_text_color(lcd_color_fg)
infobar_style.set_radius(0)
infobar_style.set_border_width(0)
infobar_style.set_pad_all(0)

lvg_color_black  	= lvgl.color_hex(0x000000)
lvg_color_red   	= lvgl.color_hex(0x990000)
lvg_color_green 	= lvgl.color_hex(0x006600)

# Packet analyser type colors
pkt_color_advert  = lvgl.color_hex(0xff9800)  # Orange
pkt_color_grp     = lvgl.color_hex(0x4caf50)  # Green
pkt_color_txt     = lvgl.color_hex(0x9c27b0)  # Purple
pkt_color_ack     = lvgl.color_hex(0x2196f3)  # Blue
pkt_color_path    = lvgl.color_hex(0x00bcd4)  # Cyan
pkt_color_unknown = lvgl.color_hex(0xf44336)  # Red
pkt_color_rssi    = lvgl.color_hex(0x888888)  # Grey
pkt_color_route_fld = lvgl.color_hex(0xf44336)  # Red
pkt_color_route_dir = lvgl.color_hex(0x4caf50)  # Green


_emoji_bytes = None
_emoji_fonts = None


def _attach_emoji(text_font, size):
    """Point a text font at the outline emoji font of the same pixel size.

    LVGL walks font.fallback when a glyph is missing, which is how names and
    messages pick up emoji without a second style. The emoji font object has
    to stay referenced or the fallback pointer dangles.
    """
    global _emoji_bytes, _emoji_fonts
    if _emoji_bytes is None:
        with open("fonts/NotoEmoji-Top200.ttf", "rb") as handle:
            _emoji_bytes = handle.read()
        _emoji_fonts = {}
    emoji_font = _emoji_fonts.get(size)
    if emoji_font is None:
        emoji_font = lvgl.tiny_ttf_create_data(_emoji_bytes, len(_emoji_bytes), size)
        _emoji_fonts[size] = emoji_font
    text_font.fallback = emoji_font
    return emoji_font


def load_text_fonts():
    """Load Montserrat with Latin-1, plus the 200 most-used outline emoji.

    The built-in LVGL fonts stop at ASCII, which is why those letters and
    emoji vanish. The file bytes must stay referenced: tiny_ttf reads them
    in place.
    """
    global font_12, font_14, font_16, _font_bytes
    if _font_bytes is not None:
        return True
    try:
        with open("fonts/Montserrat-Latin.ttf", "rb") as handle:
            _font_bytes = handle.read()
        size = len(_font_bytes)
        font_12 = lvgl.tiny_ttf_create_data(_font_bytes, size, 12)
        font_14 = lvgl.tiny_ttf_create_data(_font_bytes, size, 14)
        font_16 = lvgl.tiny_ttf_create_data(_font_bytes, size, 16)
        emoji_note = ""
        try:
            _attach_emoji(font_12, 12)
            _attach_emoji(font_14, 14)
            _attach_emoji(font_16, 16)
            emoji_note = ", emoji {}".format(len(_emoji_bytes))
        except Exception as exc:
            print("[UI] Emoji font unavailable:", exc)
        base_style.set_text_font(font_12)
        content_style.set_text_font(font_12)
        infobar_style.set_text_font(font_14)
        menubar_style.set_text_font(font_16)
        print("[UI] Latin font loaded ({} bytes{})".format(size, emoji_note))
        return True
    except Exception as exc:
        print("[UI] Latin font unavailable:", exc)
        return False


def apply_theme(name):
    """Switch the shared UI palette. Unknown names fall back to black."""
    global lcd_color_bg, lcd_color_fg, lcd_color_fg_dark
    global line_color, accent_color, accent_fg
    spec = THEMES.get(name) or THEMES[DEFAULT_THEME]
    lcd_color_bg = lvgl.color_hex(spec["bg"])
    lcd_color_fg = lvgl.color_hex(spec["fg"])
    lcd_color_fg_dark = lvgl.color_hex(spec["fg_dark"])
    line_color = lvgl.color_hex(spec["line"])
    accent_color = lvgl.color_hex(spec["accent"])
    accent_fg = lvgl.color_hex(spec["accent_fg"])
    menu_bg = lvgl.color_hex(spec["menu_bg"])
    menu_fg = lvgl.color_hex(spec["menu_fg"])

    for style in (base_style, content_style, infobar_style):
        style.set_bg_color(lcd_color_bg)
        style.set_text_color(lcd_color_fg)
    infobar_style.set_text_color(lcd_color_fg_dark)
    menubar_style.set_bg_color(menu_bg)
    menubar_style.set_text_color(menu_fg)

    for style in (base_style, content_style, menubar_style, infobar_style):
        try:
            lvgl.obj_report_style_change(style)
        except Exception:
            pass
    return name if name in THEMES else DEFAULT_THEME


def add_rule(parent, align=None):
    """1px horizontal rule. Stays out of flex layout so it cannot shrink the list."""
    rule = lvgl.obj(parent)
    rule.add_style(base_style, 0)
    rule.set_width(lvgl.pct(100))
    rule.set_height(1)
    rule.set_style_min_height(1, 0)
    rule.set_style_max_height(1, 0)
    rule.set_style_bg_color(line_color, 0)
    rule.set_style_bg_opa(255, 0)
    rule.set_style_border_width(0, 0)
    rule.set_style_pad_all(0, 0)
    rule.set_style_radius(0, 0)
    rule.set_scrollbar_mode(0)
    try:
        rule.add_flag(lvgl.obj.FLAG.IGNORE_LAYOUT)
    except Exception:
        pass
    if align is not None:
        rule.align(align, 0, 0)
    return rule
