"""Testy klienta XCAP (xcap.py): transport pamięciowy, bez sieci
i bez prawdziwego serwera IMS/XCAP. Domyślnie wyłączone: bez
konfiguracji zero wywołań transportu."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    AddressBook, is_primary_network_id, network_id_type,
    normalize_network_id,
)
from xcap import (  # noqa: E402
    InMemoryXcapTransport, ResourceList, ResourceListEntry,
    XcapClient, XcapConflictError, XcapDisabledError, XcapError,
    build_pres_rules_xml, build_resource_lists_xml,
    parse_pres_rules_xml, parse_resource_lists_xml,
    pres_rule_allows, pres_rules_from_users,
    resource_list_from_users,
)

BASE = "https://xcap.example.org/xcap-root"
USER = "armani@example.org"
FRIEND_URI = "sip:bakita@example.org"
OTHER_URI = "sip:ewa@example.org"
STRANGER_URI = "sip:obcy@example.org"


def make_client(transport=None):
    return XcapClient(base_url=BASE, user=USER,
                      transport=transport or InMemoryXcapTransport(),
                      environ={})


def make_book():
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "xcap:armani@example.org"},
        "users": [
            {"id": "bakita", "display_name": "Bakita",
             "relation": "friend", "enabled": True,
             "network_id": "xcap:bakita@example.org"},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "enabled": True,
             "network_id": "sip:ewa@example.org"},
            {"id": "ola", "display_name": "Ola",
             "relation": "friend", "enabled": False,
             "network_id": "xcap:ola@example.org"},
            {"id": "jan", "display_name": "Jan",
             "relation": "friend", "enabled": True,
             "network_id": "pager:1234567"},
        ],
    })


class DisabledByDefaultTests(unittest.TestCase):
    def test_no_config_disabled_zero_transport_calls(self):
        transport = InMemoryXcapTransport()
        client = XcapClient(transport=transport, environ={})
        self.assertFalse(client.enabled)
        for operation in (
                client.get_resource_lists,
                lambda: client.put_resource_lists([]),
                client.get_pres_rules,
                lambda: client.put_pres_rules([FRIEND_URI]),
                lambda: client.check_pres_rule(FRIEND_URI)):
            with self.assertRaises(XcapDisabledError):
                operation()
        self.assertEqual(transport.calls, [])

    def test_partial_config_still_disabled(self):
        for kwargs in ({"base_url": BASE}, {"user": USER}):
            transport = InMemoryXcapTransport()
            client = XcapClient(transport=transport, environ={},
                                **kwargs)
            self.assertFalse(client.enabled)
            with self.assertRaises(XcapDisabledError):
                client.get_resource_lists()
            self.assertEqual(transport.calls, [])

    def test_env_config_enables(self):
        transport = InMemoryXcapTransport()
        client = XcapClient(
            transport=transport,
            environ={"COMMUNICATOR_XCAP_URL": BASE,
                     "COMMUNICATOR_XCAP_USER":
                     "xcap:armani@example.org"})
        self.assertTrue(client.enabled)
        self.assertEqual(client.user, USER)
        self.assertEqual(
            client.document_url("resource-lists"),
            BASE + "/resource-lists/users/armani@example.org/index")


class ResourceListsTests(unittest.TestCase):
    def test_xml_round_trip_with_escaping(self):
        lists = [ResourceList("friends", (
            ResourceListEntry(FRIEND_URI, "Bakita <&> \"Test\""),
            ResourceListEntry(OTHER_URI, "Ewa Żółta"),
        )), ResourceList("pusta", ())]
        xml_text = build_resource_lists_xml(lists)
        self.assertIn("&lt;&amp;&gt;", xml_text)
        self.assertNotIn("<&>", xml_text)
        self.assertEqual(parse_resource_lists_xml(xml_text), lists)

    def test_put_and_get_via_memory_transport(self):
        transport = InMemoryXcapTransport()
        client = make_client(transport)
        self.assertIsNone(client.get_resource_lists())
        lists = [ResourceList("friends", (
            ResourceListEntry(FRIEND_URI, "Bakita"),))]
        etag = client.put_resource_lists(lists)
        self.assertIsNotNone(etag)
        self.assertEqual(client.get_resource_lists(), lists)
        methods = [method for method, _ in transport.calls]
        self.assertEqual(methods, ["GET", "PUT", "GET"])

    def test_parse_rejects_wrong_document(self):
        with self.assertRaises(XcapError):
            parse_resource_lists_xml("<ruleset/>")
        with self.assertRaises(XcapError):
            parse_resource_lists_xml("to nie jest xml")


class PresRulesTests(unittest.TestCase):
    def test_allow_friend_block_others_and_stranger(self):
        xml_text = build_pres_rules_xml([FRIEND_URI], [OTHER_URI])
        rules = parse_pres_rules_xml(xml_text)
        self.assertEqual(rules, {FRIEND_URI: "allow",
                                 OTHER_URI: "block"})
        self.assertTrue(pres_rule_allows(rules, FRIEND_URI))
        self.assertTrue(pres_rule_allows(xml_text, FRIEND_URI))
        self.assertFalse(pres_rule_allows(rules, OTHER_URI))
        self.assertFalse(pres_rule_allows(rules, STRANGER_URI))

    def test_put_get_and_check_via_client(self):
        client = make_client()
        self.assertFalse(client.check_pres_rule(FRIEND_URI))
        client.put_pres_rules([FRIEND_URI], [OTHER_URI])
        self.assertEqual(client.get_pres_rules(),
                         {FRIEND_URI: "allow", OTHER_URI: "block"})
        self.assertTrue(client.check_pres_rule(FRIEND_URI))
        self.assertFalse(client.check_pres_rule(OTHER_URI))
        self.assertFalse(client.check_pres_rule(STRANGER_URI))

    def test_pres_rules_from_book_friend_enabled_only(self):
        book = make_book()
        allow, block = pres_rules_from_users(book.users.values())
        # tylko friend+enabled z adresem sip/xcap; jan (pager)
        # nie ma reprezentacji SIP i jest pomijany
        self.assertEqual(allow, [FRIEND_URI])
        self.assertEqual(sorted(block),
                         [OTHER_URI, "sip:ola@example.org"])
        client = make_client()
        client.put_pres_rules_from_users(book.users.values())
        self.assertTrue(client.check_pres_rule(FRIEND_URI))
        self.assertFalse(client.check_pres_rule(OTHER_URI))
        self.assertFalse(client.check_pres_rule(STRANGER_URI))

    def test_resource_list_from_book(self):
        book = make_book()
        resource_list = resource_list_from_users(
            book.users.values())
        self.assertEqual(
            [entry.uri for entry in resource_list.entries],
            [FRIEND_URI, OTHER_URI, "sip:ola@example.org"])
        self.assertEqual(resource_list.entries[0].display_name,
                         "Bakita")


class ETagTests(unittest.TestCase):
    def test_if_match_sent_and_conflict_412(self):
        transport = InMemoryXcapTransport()
        client = make_client(transport)
        lists = [ResourceList("friends", (
            ResourceListEntry(FRIEND_URI, "Bakita"),))]
        client.put_resource_lists(lists)
        client.get_resource_lists()
        # ktoś inny zmienia dokument na serwerze
        url = client.document_url("resource-lists")
        other = make_client(transport)
        other.put_resource_lists([ResourceList("inne", ())])
        # nasz PUT ze starym ETag: 412, bez nadpisania
        with self.assertRaises(XcapConflictError):
            client.put_resource_lists(lists)
        self.assertEqual(other.get_resource_lists(),
                         [ResourceList("inne", ())])
        self.assertIn(("PUT", url), transport.calls)

    def test_fresh_put_after_get_works(self):
        transport = InMemoryXcapTransport()
        client = make_client(transport)
        client.put_resource_lists([ResourceList("a", ())])
        client.get_resource_lists()
        client.put_resource_lists([ResourceList("b", ())])
        self.assertEqual(client.get_resource_lists(),
                         [ResourceList("b", ())])


class XcapIdTypeTests(unittest.TestCase):
    def test_valid_xcap_id(self):
        self.assertEqual(normalize_network_id("xcap:armani@example.org"),
                         "xcap:armani@example.org")
        self.assertEqual(
            normalize_network_id("xcap:Armani@Example.ORG"),
            "xcap:Armani@example.org")
        self.assertEqual(network_id_type("xcap:armani@example.org"),
                         "xcap")
        self.assertTrue(
            is_primary_network_id("xcap:armani@example.org"))
        book = make_book()
        self.assertEqual(book.self_user.network_id,
                         "xcap:armani@example.org")
        self.assertEqual(
            book.require_friend("xcap:bakita@example.org").id,
            "bakita")
        with self.assertRaises(PermissionError):
            book.require_friend("xcap:obcy@example.org")

    def test_invalid_xcap_id(self):
        for raw in ("xcap:armani", "xcap:@example.org",
                    "xcap:armani@", "xcap:armani@example..org",
                    "xcap:ar mani@example.org",
                    "xcap:armani@-example.org",
                    "xcap:" + "a" * 30 + "@example.org"):
            with self.assertRaises(ValueError, msg=raw):
                normalize_network_id(raw)


if __name__ == "__main__":
    unittest.main()
