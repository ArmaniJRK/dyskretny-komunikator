import unittest

from iot_defense import (assess_password, audit_own_device,
                         security_checklist)


class TestPasswordAssessment(unittest.TestCase):
    def test_default_password_is_zero(self):
        result = assess_password("admin")
        self.assertEqual(result.score, 0)
        self.assertTrue(result.is_common_weak)
        self.assertTrue(any("domyślne" in w for w in result.warnings))

    def test_strong_passphrase_scores_high(self):
        result = assess_password("Kot!Na-Dachu#2027-Lin")
        self.assertGreaterEqual(result.score, 3)
        self.assertFalse(result.is_common_weak)

    def test_short_digits_only(self):
        result = assess_password("1234")
        self.assertEqual(result.score, 0)
        self.assertTrue(any("cyfry" in w.lower()
                            or "krótsze" in w for w in result.warnings))

    def test_classes_detected(self):
        result = assess_password("Abcdef1!")
        self.assertIn("małe litery", result.classes)
        self.assertIn("wielkie litery", result.classes)
        self.assertIn("cyfry", result.classes)
        self.assertIn("znaki specjalne", result.classes)


class TestAuditOwnDevice(unittest.TestCase):
    def test_open_ports_reported_with_advice(self):
        open_set = {23, 80, 554}
        audit = audit_own_device(
            "192.168.1.50",
            connect=lambda h, p, t: p in open_set)
        self.assertEqual(set(audit.open_ports), open_set)
        telnet = [f for f in audit.findings if f.port == 23][0]
        self.assertEqual(telnet.risk, "krytyczne")
        self.assertIn("Telnet", telnet.advice)
        self.assertTrue(any("firmware" in r
                            for r in audit.recommendations))

    def test_no_open_ports(self):
        audit = audit_own_device("kamera.local",
                                 connect=lambda h, p, t: False)
        self.assertEqual(audit.open_ports, ())
        self.assertEqual(audit.findings, ())

    def test_range_scan_rejected(self):
        with self.assertRaises(ValueError):
            audit_own_device("192.168.1.0/24",
                             connect=lambda h, p, t: True)
        with self.assertRaises(ValueError):
            audit_own_device("192.168.1.1-192.168.1.50",
                             connect=lambda h, p, t: True)

    def test_only_catalog_tcp_ports_checked(self):
        checked = []
        audit_own_device("192.168.1.50",
                         connect=lambda h, p, t: checked.append(p) or False)
        self.assertIn(23, checked)    # Telnet
        self.assertIn(1883, checked)  # MQTT
        self.assertNotIn(1900, checked)   # UPnP SSDP to UDP
        self.assertNotIn(47808, checked)  # BACnet to UDP


class TestChecklist(unittest.TestCase):
    def test_checklist_items(self):
        items = security_checklist()
        ids = {item["id"] for item in items}
        self.assertIn("default-password", ids)
        self.assertIn("upnp", ids)
        self.assertIn("segmentation", ids)
        for item in items:
            self.assertTrue(item["title"])
            self.assertTrue(item["detail"])


if __name__ == "__main__":
    unittest.main()
