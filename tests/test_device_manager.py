import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.devices.device_manager import (
    adb_command, ssh_command, arduino_compile_command, arduino_upload_command, device_inventory_ids,
)


class DeviceManagerTests(unittest.TestCase):
    @patch("app.devices.device_manager.shutil.which", return_value="C:/Android/platform-tools/adb.exe")
    def test_adb_command_targets_selected_device(self, _which):
        cmd = adb_command("ZX1G22", "shell", "getprop")
        self.assertEqual(cmd[1:4], ["-s", "ZX1G22", "shell"])

    @patch("app.devices.device_manager.shutil.which", return_value="C:/Windows/System32/OpenSSH/ssh.exe")
    def test_ssh_command_has_user_host_port_and_timeout(self, _which):
        cmd = ssh_command("raspberrypi.local", "pi", 2222, "uname -a")
        self.assertIn("-p", cmd)
        self.assertIn("2222", cmd)
        self.assertEqual(cmd[-2], "pi@raspberrypi.local")
        self.assertEqual(cmd[-1], "uname -a")

    @patch("app.devices.device_manager.shutil.which", return_value="C:/Tools/arduino-cli.exe")
    def test_arduino_compile_command(self, _which):
        with tempfile.TemporaryDirectory() as folder:
            cmd = arduino_compile_command("arduino:avr:uno", folder)
            self.assertIn("compile", cmd)
            self.assertIn("--fqbn", cmd)
            self.assertEqual(cmd[-1], str(Path(folder).resolve()))

    @patch("app.devices.device_manager.shutil.which", return_value="C:/Tools/arduino-cli.exe")
    def test_arduino_upload_requests_verify(self, _which):
        with tempfile.TemporaryDirectory() as folder:
            cmd = arduino_upload_command("esp32:esp32:esp32", "COM5", folder)
            self.assertIn("--upload", cmd)
            self.assertIn("--verify", cmd)
            self.assertIn("COM5", cmd)

    @patch("app.devices.device_manager.shutil.which", return_value="C:/Windows/System32/OpenSSH/ssh.exe")
    def test_rejects_bad_ssh_host(self, _which):
        with self.assertRaises(ValueError):
            ssh_command("bad host; del", "pi", 22, "uname")

    @patch("app.devices.device_manager.shutil.which", return_value="C:/Android/platform-tools/adb.exe")
    def test_rejects_invalid_adb_serial(self, _which):
        with self.assertRaises(ValueError):
            adb_command("device; rm -rf", "shell", "id")

    def test_device_inventory_ids_include_android_and_com_ports(self):
        inventory = {
            "android": [{"serial": "ZX1G22", "state": "device"}],
            "serial": [{"device": "COM5", "description": "USB Serial"}],
        }
        inventory["ios"] = ["00008110-001234567890001E"]
        inventory["fastboot"] = [{"serial": "ABC123", "details": "product:foo"}]
        inventory["usb"] = ["Instance ID: USB\\VID_1234&PID_5678\\A1", "Device Description: USB Device"]
        inventory["bluetooth"] = ["Instance ID: BTH\\MS_BTHBRB\\7&123"]
        self.assertEqual(
            device_inventory_ids(inventory),
            {"android:ZX1G22", "serial:COM5", "ios:00008110-001234567890001E", "fastboot:ABC123", "usb:USB\\VID_1234&PID_5678\\A1", "bluetooth:BTH\\MS_BTHBRB\\7&123"},
        )


if __name__ == "__main__":
    unittest.main()
