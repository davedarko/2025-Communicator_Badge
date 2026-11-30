import asyncio as aio
import time
import lvgl
from machine import I2C

from hardware import board
from hardware.datafile import Config
from hardware.display import Display
from hardware.keyboard import Keyboard
from net.lora import LoraRadio
from net.crypto import Crypto
from ui import styles

badge_obj = None  # Singleton reference for use in the python shell for debugging

class Badge:
    """Badge object that manages all the badge's hardware and configuration.
    This is a singleton accessed by all the apps.
    From the REPL, you can `from hardware.badge import badge_obj` to get this.
    """
    def __init__(self):
        global badge_obj
        if badge_obj is not None:
            return
        badge_obj = self

        # Load badge config settings
        self.config = Config()
        # Initialize all the default values
        self._setup_defaults()

        print("Initializing badge hardware...")
        # Reserve controller 0 for the SAO header so it never collides with the keyboard bus.
        self.sao_i2c = I2C(0, scl=board.SAO_SCL, sda=board.SAO_SDA, freq=400000)

        board.DEBUG_LED.off()  # Default LED off

        # Setup radio
        tx_power = self.get_int("radio_tx_power")
        frequency = self.get_float("radio_frequency")
        bandwidth = self.get_float("radio_bandwidth")
        spreading_factor = self.get_int("radio_spreading_factor")
        coding_rate = self.get_int("radio_coding_rate")
        self.send_cooldown_ms = self.get_int("send_cooldown_ms")

        print (
            "Initializing LoRa radio tx power {}, frequency {}, bandwidth {}, SF{}, CR{}."
            .format(tx_power, frequency, bandwidth, spreading_factor, coding_rate)
        )
        self.lora: LoraRadio = LoraRadio(
            board.DEBUG_LED,
            tx_power=tx_power,
            frequency=frequency,
            bandwidth=bandwidth,
            spreading_factor=spreading_factor,
            coding_rate=coding_rate,
        )

        # Setup Display and Input
        self.display: Display = Display()
        self.display.backlight.duty(500)
        self.keyboard: Keyboard = Keyboard()

        self.keyboard.register_meta_action("p", self.take_screenshot)

        self.crypto = Crypto()

        # Create task to run to check hardware, and update singleton reference
        self.task = aio.create_task(self.run())

    def _setup_defaults(self):
        self._setup_default_config_value("alias", "")
        self._setup_default_config_value("nametag", "Your Name Here!")
        self._setup_default_config_value("nametag_show_image", b'false')
        self._setup_default_config_value("nametag_image", b'images/headshots/wrencher.png')
        # MeshCore EU/UK Narrow (Berlin / EU default since late 2025)
        self._setup_default_int("radio_tx_power", b'22')
        self._setup_default_float("radio_frequency", b'869.618')
        self._setup_default_float("radio_bandwidth", b'62.5')
        self._setup_default_int("radio_spreading_factor", b'8')
        self._setup_default_int("radio_coding_rate", b'8')
        self._migrate_radio_to_eu_uk_narrow()
        self._setup_default_int("chat_ttl", b'3')
        self._setup_default_int("send_cooldown_ms", b'1')
        # "black" (red rules, white type) or "green" (original LCD).
        self._setup_default_config_value("theme_color", b"black")
        self._apply_theme()

    def _apply_theme(self):
        name = self.config.get("theme_color") or b"black"
        if isinstance(name, bytes):
            name = name.decode()
        styles.apply_theme(str(name).strip() or styles.DEFAULT_THEME)

    def _setup_default_config_value(self, key, default_value):
        if key not in self.config.db.keys():
            print ("Key {} not found, initialized with {}.".format(key, default_value))
            self.config.set(key, default_value)

    def _setup_default_int(self, key, default_value):
        self._setup_default_config_value(key, default_value)
        val = self.config.get(key)
        if isinstance(val, bytes):
            val = val.decode()
        try:
            int(val)
        except ValueError:
            print("Key {} has invalid int {}, reverting to default {}.".format(key, val, default_value))
            self.config.set(key, default_value)

    def _setup_default_float(self, key, default_value):
        self._setup_default_config_value(key, default_value)
        val = self.config.get(key)
        if isinstance(val, bytes):
            val = val.decode()
        try:
            float(val)
        except ValueError:
            print("Key {} has invalid float {}, reverting to default {}.".format(key, val, default_value))
            self.config.set(key, default_value)

    def _migrate_radio_to_eu_uk_narrow(self):
        """Replace the old EU-meshcore radio block (869.525 / BW250 / SF7 / CR5).

        Stored keys are not overwritten by _setup_default_*, so a one-shot
        migration is required for badges that already booted once.
        """
        freq = self.config.get("radio_frequency")
        if isinstance(freq, bytes):
            freq = freq.decode()
        if freq != "869.525":
            return
        print("Migrating radio config to MeshCore EU/UK Narrow (869.618 MHz, BW 62.5, SF8, CR8).")
        self.config.set("radio_frequency", b"869.618")
        self.config.set("radio_bandwidth", b"62.5")
        self.config.set("radio_spreading_factor", b"8")
        self.config.set("radio_coding_rate", b"8")
        self.config.set("radio_tx_power", b"22")
        self.config.flush()

    def get_int(self, key):
        val = self.config.get(key)
        if isinstance(val, bytes):
            val = val.decode()
        return int(val)

    def get_float(self, key):
        val = self.config.get(key)
        if isinstance(val, bytes):
            val = val.decode()
        return float(val)

    async def run(self):
        print("Running badge task...")
        while True:
            await self.keyboard.read_hw()
            await aio.sleep_ms(1)

    def check_background_current_app(self):
        return False

    def take_screenshot(self):
        try:
            print("Taking screenshot...")
            scr = lvgl.screen_active()
            snapshot = lvgl.snapshot_take(scr, lvgl.COLOR_FORMAT.RGB565)
            if snapshot:
                data_size = snapshot.data_size
                buffer = snapshot.data.__dereference__(data_size)
                
                filename = f"/data/screenshot_{time.ticks_ms()}.raw"
                with open(filename, "wb") as f:
                    f.write(buffer)
                print(f"Screenshot saved to {filename}")
                snapshot.destroy()
        except Exception as e:
            print("Failed to take screenshot:", e)
