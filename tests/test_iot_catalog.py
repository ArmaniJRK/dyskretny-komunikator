import unittest

from communicator import network_id_type, normalize_network_id
from iot_catalog import (IOT_ID_TYPES, device_types_for_port,
                         get_iot_device_type, get_iot_protocol,
                         identify_own_device, iot_categories,
                         list_iot_device_types, list_iot_protocols,
                         normalize_iot_id, protocols_for_port)


class IoTIdTests(unittest.TestCase):
    def test_canonical_ids(self):
        self.assertEqual(normalize_network_id("mqtt:Broker.Local"),
                         "mqtt:broker.local")
        self.assertEqual(normalize_network_id("mqtt:broker.local:1883"),
                         "mqtt:broker.local")  # domyślny port pomijany
        self.assertEqual(normalize_network_id("mqtt:broker.local:8883"),
                         "mqtt:broker.local:8883")
        self.assertEqual(normalize_network_id("coap:192.168.1.50"),
                         "coap:192.168.1.50")
        self.assertEqual(
            normalize_network_id("rtsp://Kamera.Local/stream1"),
            "rtsp:kamera.local/stream1")
        self.assertEqual(normalize_network_id("onvif:kamera.local"),
                         "onvif:kamera.local")
        self.assertEqual(normalize_network_id("modbus:plc.local/01"),
                         "modbus:plc.local/1")
        self.assertEqual(
            normalize_network_id("bacnet:sterownik.local/1234"),
            "bacnet:sterownik.local/1234")
        self.assertEqual(normalize_network_id("upnp:router.local"),
                         "upnp:router.local")
        self.assertEqual(normalize_network_id("telnet:192.168.1.1:2323"),
                         "telnet:192.168.1.1:2323")

    def test_network_id_type(self):
        for kind in IOT_ID_TYPES:
            self.assertEqual(network_id_type(f"{kind}:host.local"), kind)

    def test_bad_ids_rejected(self):
        for bad in ("mqtt:", "mqtt:zla nazwa.local",
                    "mqtt:uzytkownik:haslo@broker.local",
                    "rtsp:admin:haslo@kamera.local/stream1",
                    "mqtt:broker.local:0", "mqtt:broker.local:70000",
                    "mqtt:broker.local:abc",
                    "modbus:plc.local/248", "modbus:plc.local/abc",
                    "bacnet:sterownik.local/4194304",
                    "coap:-zla-.local", "onvif:kamera.local/zla sciezka"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_network_id(bad)

    def test_long_id_rejected(self):
        with self.assertRaises(ValueError):
            normalize_iot_id(
                "rtsp", "bardzo.dluga.nazwa.kamery.local/glowny-stream1")


class IoTCatalogTests(unittest.TestCase):
    def test_catalog_covers_expected_devices_and_protocols(self):
        device_keys = {d.key for d in list_iot_device_types()}
        for key in ("ip-camera", "router", "nas", "printer", "plc",
                    "scada-hmi", "mqtt-broker", "sensor"):
            self.assertIn(key, device_keys)
        protocol_keys = {p.key for p in list_iot_protocols()}
        for key in ("mqtt", "coap", "modbus", "bacnet", "rtsp",
                    "onvif", "upnp", "telnet"):
            self.assertIn(key, protocol_keys)
        self.assertIn("kamery", iot_categories())

    def test_device_protocols_exist_in_catalog(self):
        protocol_keys = {p.key for p in list_iot_protocols()}
        for device in list_iot_device_types():
            self.assertTrue(set(device.protocols) <= protocol_keys,
                            device.key)
            self.assertTrue(set(device.id_types) <= set(IOT_ID_TYPES),
                            device.key)

    def test_lookup_and_category_filter(self):
        self.assertEqual(get_iot_device_type("ip-camera").name,
                         "Kamera IP")
        self.assertEqual(get_iot_protocol("modbus").ports[0].port, 502)
        cameras = list_iot_device_types("kamery")
        self.assertEqual({d.key for d in cameras},
                         {"ip-camera", "nvr-dvr"})
        with self.assertRaises(KeyError):
            get_iot_device_type("nie-ma")
        with self.assertRaises(KeyError):
            get_iot_protocol("nie-ma")

    def test_port_lookup(self):
        self.assertEqual(
            [p.key for p in protocols_for_port(1883)], ["mqtt"])
        self.assertEqual(
            [p.key for p in protocols_for_port(5683, "udp")], ["coap"])
        self.assertEqual(protocols_for_port(5683, "tcp"), ())
        keys = {d.key for d in device_types_for_port(554)}
        self.assertIn("ip-camera", keys)

    def test_identify_own_device(self):
        guesses = identify_own_device([554, 80, (3702, "udp")])
        self.assertEqual(guesses[0].key, "ip-camera")
        guesses = identify_own_device([502, 102])
        self.assertEqual(guesses[0].key, "plc")
        self.assertEqual(identify_own_device([65000]), ())


if __name__ == "__main__":
    unittest.main()
