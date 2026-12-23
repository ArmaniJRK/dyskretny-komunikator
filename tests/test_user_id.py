"""Testy reguły ID użytkownika: podstawowe ID to adres sieciowy
(MAC/IP/pager itd., jak pager bez numeru telefonu), a numer
telefonu jest tylko opcjonalnym alternatywnym ID — nigdy wymaganym
i nigdy nie zastępuje adresu sieciowego. Sam numer/adres obcego
nie daje połączenia: tylko friend+enabled z książki właściciela."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    ID_TYPE_CATALOG, NETWORK_ID_BYTES, AddressBook, BookMode,
    Communicator, ParsedCommand, Relation, UserProfile,
    command_help_text, import_contacts, is_phone_network_id,
    is_primary_network_id, list_network_id_types, main,
    network_id_type, network_id_types_help_text,
    normalize_network_id, normalize_phone_number,
    parse_thought_command,
)
from telemetry import (  # noqa: E402
    ALLOWED_ATTRIBUTE_KEYS, Telemetry, sanitize_attributes,
    set_telemetry,
)

SELF_PHONE = "+48500111222"
BAKITA_PHONE = "+48600100200"


def make_book():
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01",
                 "phone": SELF_PHONE},
        "users": [
            {"id": "bakita", "display_name": "Bakita",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59994,
             "network_id": "02:00:00:00:00:02",
             "phone": BAKITA_PHONE},
            {"id": "jan", "display_name": "Jan",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59995,
             "network_id": "pager:1234567"},
            {"id": "ewa", "display_name": "Ewa",
             "relation": "acquaintance", "enabled": True,
             "address": "127.0.0.1", "port": 59996,
             "network_id": "02:00:00:00:00:04",
             "phone": "+48600300400"},
            {"id": "spam", "display_name": "Spam",
             "relation": "blocked", "enabled": True,
             "address": "127.0.0.1", "port": 59997,
             "network_id": "02:00:00:00:00:05",
             "phone": "+48600500600"},
            {"id": "ola", "display_name": "Ola",
             "relation": "friend", "enabled": False,
             "address": "127.0.0.1", "port": 59998,
             "network_id": "02:00:00:00:00:06",
             "phone": "+48600700800"},
        ],
    })


class PrimaryIdWithoutPhoneTests(unittest.TestCase):
    def test_user_without_phone_works_on_mac_alone(self):
        book = make_book()
        book.set_phone("bakita", None)
        self.assertIsNone(book.get("bakita").phone)
        self.assertEqual(book.require_friend("bakita").id, "bakita")
        self.assertEqual(
            book.require_friend("02:00:00:00:00:02").id, "bakita")
        self.assertEqual(
            [u.id for u in book.resolve_selection("bakita")],
            ["bakita"])
        self.assertEqual(
            [u.id for u in book.resolve_selection("02:00:00:00:00:02")],
            ["bakita"])

    def test_pager_user_without_phone(self):
        book = make_book()
        self.assertIsNone(book.get("jan").phone)
        self.assertEqual(book.get("jan").network_id, "pager:1234567")
        self.assertEqual(book.require_friend("pager:1234567").id, "jan")
        self.assertEqual(book.require_friend("capcode:1234567").id, "jan")
        self.assertEqual(
            [u.id for u in book.resolve_selection("pager:1234567")],
            ["jan"])


class PagerNormalizationTests(unittest.TestCase):
    def test_pager_and_capcode_canonical(self):
        self.assertEqual(normalize_network_id("pager:1234567"),
                         "pager:1234567")
        self.assertEqual(normalize_network_id("capcode:1234567"),
                         "pager:1234567")
        self.assertEqual(normalize_network_id("PAGER:42"), "pager:42")
        # zera wiodące CAP code są zachowane
        self.assertEqual(normalize_network_id("capcode:0123456"),
                         "pager:0123456")
        self.assertEqual(normalize_network_id("pager:0000001"),
                         "pager:0000001")
        self.assertEqual(network_id_type("pager:1234567"), "pager")
        self.assertEqual(network_id_type("capcode:1234567"), "pager")
        self.assertTrue(is_primary_network_id("pager:1234567"))
        self.assertFalse(is_phone_network_id("pager:1234567"))

    def test_bad_pager_rejected(self):
        for bad in ("pager:", "pager:12345678", "capcode:12345678",
                    "pager:12a45", "pager:+48123", "capcode:abcdefg"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_network_id(bad)

    def test_bare_digits_still_ambiguous(self):
        for bad in ("1234567", "600100200", "0123456"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_network_id(bad)


class PhoneAlternativeIdTests(unittest.TestCase):
    def test_normalize_phone_number(self):
        self.assertEqual(normalize_phone_number("+48600100200"),
                         BAKITA_PHONE)
        self.assertEqual(normalize_phone_number("+48 600 100 200"),
                         BAKITA_PHONE)
        self.assertEqual(normalize_phone_number("600100200"),
                         BAKITA_PHONE)
        self.assertEqual(normalize_phone_number("phone:+48600100200"),
                         BAKITA_PHONE)
        self.assertEqual(normalize_phone_number("msisdn:600100200"),
                         BAKITA_PHONE)

    def test_bad_phone_rejected(self):
        for bad in ("", "12345", "+0123", "telefon", "+48abc100200",
                    "pager:1234567"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_phone_number(bad)

    def test_phone_is_not_primary_id(self):
        for value in ("phone:+48600100200", "msisdn:+48600100200",
                      "+48600100200"):
            self.assertTrue(is_phone_network_id(value), value)
            self.assertFalse(is_primary_network_id(value), value)
        for value in ("02:00:00:00:00:02", "192.168.1.50",
                      "pager:1234567", "imei:356938035643809"):
            self.assertTrue(is_primary_network_id(value), value)
            self.assertFalse(is_phone_network_id(value), value)

    def test_profile_phone_normalized_to_e164(self):
        user = UserProfile(id="jan", display_name="Jan",
                           relation=Relation.FRIEND,
                           network_id="pager:1234567",
                           phone="600 100 200")
        self.assertEqual(user.phone, BAKITA_PHONE)
        self.assertEqual(user.network_id, "pager:1234567")
        for empty in (None, "", "   "):
            user = UserProfile(id="jan", display_name="Jan",
                               relation=Relation.FRIEND, phone=empty)
            self.assertIsNone(user.phone)
        with self.assertRaises(ValueError):
            UserProfile(id="jan", display_name="Jan",
                        relation=Relation.FRIEND, phone="12345")


class PhoneMigrationTests(unittest.TestCase):
    def test_network_id_phone_moves_to_phone_field(self):
        for raw in ("phone:+48600100200", "msisdn:+48600100200",
                    "+48600100200"):
            user = UserProfile(id="jan", display_name="Jan",
                               relation=Relation.FRIEND, network_id=raw)
            self.assertIsNone(user.network_id, raw)
            self.assertEqual(user.phone, BAKITA_PHONE, raw)

    def test_migration_same_number_ok_conflict_rejected(self):
        user = UserProfile(id="jan", display_name="Jan",
                           relation=Relation.FRIEND,
                           network_id="phone:+48600100200",
                           phone="600100200")
        self.assertIsNone(user.network_id)
        self.assertEqual(user.phone, BAKITA_PHONE)
        with self.assertRaises(ValueError):
            UserProfile(id="jan", display_name="Jan",
                        relation=Relation.FRIEND,
                        network_id="phone:+48600100200",
                        phone="+48600900900")

    def test_old_book_loads_with_migration(self):
        book = AddressBook.from_dict({
            "self": {"id": "armani", "display_name": "Armani",
                     "network_id": "phone:+48500111222"},
            "users": [
                {"id": "bakita", "display_name": "Bakita",
                 "relation": "friend",
                 "network_id": "msisdn:+48600100200"},
            ],
        })
        self.assertIsNone(book.self_user.network_id)
        self.assertEqual(book.self_user.phone, SELF_PHONE)
        self.assertIsNone(book.get("bakita").network_id)
        self.assertEqual(book.get("bakita").phone, BAKITA_PHONE)
        # zapisana książka nie ma już telefonu jako network_id
        data = book.to_dict()
        self.assertNotIn("network_id", data["self"])
        self.assertEqual(data["users"][0]["phone"], BAKITA_PHONE)
        self.assertNotIn("network_id", data["users"][0])

    def test_set_network_id_rejects_phone(self):
        book = make_book()
        for raw in ("phone:+48600900900", "msisdn:+48600900900",
                    "+48600900900"):
            with self.assertRaises(ValueError, msg=raw) as ctx:
                book.set_network_id("bakita", raw)
            message = str(ctx.exception)
            self.assertIn("alternatywne ID", message)
            self.assertIn("--set-phone", message)
            self.assertNotIn("600900900", message)
        # adres sieciowy bez zmian po odmowach
        self.assertEqual(book.get("bakita").network_id,
                         "02:00:00:00:00:02")
        # pager jako podstawowe ID działa
        user = book.set_network_id("bakita", "capcode:7654321")
        self.assertEqual(user.network_id, "pager:7654321")
        self.assertEqual(user.phone, BAKITA_PHONE)


class SetPhoneTests(unittest.TestCase):
    def test_set_phone_self_and_contact_and_clear(self):
        book = make_book()
        user = book.set_phone("armani", "500 111 999")
        self.assertEqual(user.phone, "+48500111999")
        self.assertEqual(book.self_user.phone, "+48500111999")
        self.assertEqual(book.self_user.network_id,
                         "02:00:00:00:00:01")
        user = book.set_phone("jan", "+48 600 900 900")
        self.assertEqual(user.phone, "+48600900900")
        self.assertEqual(user.network_id, "pager:1234567")
        self.assertIsNone(book.set_phone("jan", None).phone)
        book.set_phone("jan", "+48600900900")
        self.assertIsNone(book.set_phone("jan", "usun").phone)
        self.assertIsNone(book.set_phone("armani", "").phone)

    def test_set_phone_bad_number_and_unknown_user(self):
        book = make_book()
        with self.assertRaises(ValueError):
            book.set_phone("jan", "12345")
        with self.assertRaises(ValueError):
            book.set_phone("nieznajomy", "+48600900900")
        self.assertIsNone(book.get("jan").phone)

    def test_duplicate_phone_rejected_without_number_in_message(self):
        book = make_book()
        with self.assertRaises(ValueError) as ctx:
            book.set_phone("jan", BAKITA_PHONE)
        self.assertNotIn("600100200", str(ctx.exception))
        self.assertIn("bakita", str(ctx.exception))
        self.assertIn("jan", str(ctx.exception))
        self.assertIsNone(book.get("jan").phone)  # rollback
        with self.assertRaises(ValueError):
            book.set_phone("armani", BAKITA_PHONE)
        self.assertEqual(book.self_user.phone, SELF_PHONE)
        with self.assertRaises(ValueError):
            book.add_user(UserProfile(
                id="zofia", display_name="Zofia",
                relation=Relation.ACQUAINTANCE, phone=BAKITA_PHONE))
        self.assertIsNone(book.get("zofia"))


class FindAndResolveByPhoneTests(unittest.TestCase):
    def test_find_by_phone_and_network_id(self):
        book = make_book()
        self.assertEqual(book.find_by_phone(BAKITA_PHONE).id, "bakita")
        self.assertEqual(book.find_by_phone("600100200").id, "bakita")
        self.assertEqual(
            book.find_by_phone("phone:+48 600 100 200").id, "bakita")
        self.assertEqual(book.find_by_phone(SELF_PHONE).id, "armani")
        self.assertIsNone(book.find_by_phone("+48600900900"))
        self.assertEqual(
            book.find_by_network_id("02:00:00:00:00:02").id, "bakita")
        self.assertEqual(
            book.find_by_network_id("capcode:1234567").id, "jan")
        self.assertEqual(
            book.find_by_network_id("02:00:00:00:00:01").id, "armani")
        self.assertEqual(
            book.find_by_network_id("phone:+48600100200").id, "bakita")
        self.assertIsNone(book.find_by_network_id("pager:9999999"))
        with self.assertRaises(ValueError):
            book.find_by_phone("12345")
        with self.assertRaises(ValueError):
            book.find_by_network_id("1234567")

    def test_resolve_friend_by_phone(self):
        book = make_book()
        for selector in (BAKITA_PHONE, "phone:+48600100200",
                         "msisdn:+48600100200", "+48 600 100 200",
                         "600100200"):
            self.assertEqual(
                book.resolve_friend_selector(selector).id, "bakita",
                selector)
            self.assertEqual(
                [u.id for u in book.resolve_selection(selector)],
                ["bakita"], selector)
            self.assertEqual(book.require_friend(selector).id, "bakita")

    def test_phone_does_not_connect_stranger(self):
        book = make_book()
        # numer spoza książki
        for selector in ("+48600900900", "phone:+48600900900",
                         "pager:9999999", "02:00:00:00:00:99"):
            with self.assertRaises(PermissionError, msg=selector):
                book.require_friend(selector)
            with self.assertRaises(PermissionError, msg=selector):
                book.resolve_selection(selector)
        # numer kontaktu, który nie jest friend+enabled
        for selector in ("+48600300400",   # ewa: acquaintance
                         "+48600500600",   # spam: blocked
                         "+48600700800",   # ola: friend, disabled
                         "02:00:00:00:00:04",
                         "02:00:00:00:00:06"):
            with self.assertRaises(PermissionError, msg=selector):
                book.require_friend(selector)
        # własny numer/adres też nie daje połączenia
        for selector in (SELF_PHONE, "02:00:00:00:00:01", "armani"):
            with self.assertRaises(PermissionError, msg=selector):
                book.require_friend(selector)

    def test_all_noone_unchanged(self):
        book = make_book()
        self.assertEqual(
            [u.id for u in book.resolve_selection("all")],
            ["bakita", "jan"])
        self.assertEqual(book.resolve_selection("noone"), [])
        self.assertEqual(
            [u.id for u in book.resolve_selection("JAN")], ["jan"])


class ImportContactsPhoneTests(unittest.TestCase):
    def test_invalid_or_duplicate_phone_zeroed_not_fatal(self):
        book = make_book()
        added, skipped = import_contacts(book, [
            ("Zofia Testowa", "nie-numer"),
            ("Anna Testowa", BAKITA_PHONE),   # numer bakity
            ("Maria Testowa", "600900900"),   # polski skrót
        ], "phone")
        self.assertEqual((added, skipped), (3, 0))
        self.assertIsNone(book.get("zofia-testowa").phone)
        self.assertIsNone(book.get("anna-testowa").phone)
        self.assertEqual(book.get("maria-testowa").phone,
                         "+48600900900")
        for user_id in ("zofia-testowa", "anna-testowa",
                        "maria-testowa"):
            self.assertFalse(book.can_connect(user_id))


class CommandParserTests(unittest.TestCase):
    def test_id_telefon_commands(self):
        self.assertEqual(
            parse_thought_command("id telefon +48600100200"),
            ParsedCommand("set_self_phone", text="+48600100200"))
        self.assertEqual(
            parse_thought_command("id telefon +48 600 100 200"),
            ParsedCommand("set_self_phone",
                          text="+48 600 100 200"))
        self.assertEqual(
            parse_thought_command("id telefon usun"),
            ParsedCommand("set_self_phone", text=None))
        self.assertIsNone(parse_thought_command("id telefon"))

    def test_book_phone_commands(self):
        self.assertEqual(
            parse_thought_command("dodaj telefon jan +48600100200"),
            ParsedCommand("set_phone", target_id="jan",
                          text="+48600100200"))
        self.assertEqual(
            parse_thought_command("dodaj telefon jan +48 600 100 200"),
            ParsedCommand("set_phone", target_id="jan",
                          text="+48 600 100 200"))
        self.assertEqual(
            parse_thought_command("usun telefon jan"),
            ParsedCommand("remove_phone", target_id="jan"))
        self.assertEqual(
            parse_thought_command("usuń telefon jan"),
            ParsedCommand("remove_phone", target_id="jan"))
        # stare komendy książki bez zmian
        self.assertEqual(
            parse_thought_command("dodaj jan Jan znajomy").command,
            "add_user")
        self.assertEqual(
            parse_thought_command("usun jan").command, "remove_user")
        self.assertEqual(
            parse_thought_command(
                "dodaj adres jan pager:1234567").command,
            "add_network_id")

    def test_book_mode_gating(self):
        mode = BookMode()
        self.assertIsNotNone(mode.blocked_hint("set_phone"))
        self.assertIsNotNone(mode.blocked_hint("remove_phone"))
        # własny numer dostępny zawsze, także poza książką
        self.assertIsNone(mode.blocked_hint("set_self_phone"))
        mode.enter()
        self.assertIsNone(mode.blocked_hint("set_phone"))
        self.assertIsNone(mode.blocked_hint("remove_phone"))

    def test_help_mentions_pager_and_phone(self):
        help_text = command_help_text()
        self.assertIn("pager:1234567", help_text)
        self.assertIn("id telefon", help_text)
        self.assertIn("dodaj telefon", help_text)
        self.assertIn("usun telefon", help_text)


class CommunicatorPhoneCommandTests(unittest.TestCase):
    def setUp(self):
        self.book = make_book()
        self.session = Communicator(
            address_book=self.book, peer_user_id="bakita",
            listen_port=0, passphrase="test-haslo-dlugie")

    def tearDown(self):
        self.session.sock.close()
        set_telemetry(Telemetry())

    def run_command(self, text):
        parsed = parse_thought_command(
            text, self.book.users.values())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.session._execute_spoken(parsed)
        return output.getvalue()

    def test_self_phone_command_shows_own_number(self):
        output = self.run_command("id telefon +48500999888")
        self.assertEqual(self.book.self_user.phone, "+48500999888")
        self.assertIn("+48500999888", output)
        output = self.run_command("id telefon usun")
        self.assertIsNone(self.book.self_user.phone)
        self.assertIn("Usunięto", output)

    def test_book_phone_commands_mask_contact_number(self):
        # poza książką komenda jest blokowana podpowiedzią
        output = self.run_command("dodaj telefon jan +48600900900")
        self.assertIn("ksiazka", output)
        self.assertIsNone(self.book.get("jan").phone)
        self.session.book_mode.enter()
        output = self.run_command("dodaj telefon jan +48600900900")
        self.assertEqual(self.book.get("jan").phone, "+48600900900")
        self.assertNotIn("600900900", output)
        self.assertIn("+48*****900", output)
        output = self.run_command("usun telefon jan")
        self.assertIsNone(self.book.get("jan").phone)
        self.assertNotIn("600900900", output)


class CliSetPhoneTests(unittest.TestCase):
    def test_set_phone_and_clear_and_reject_phone_network_id(self):
        book = make_book()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "address_book.json"
            book.save(path)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = main(["--address-book", str(path),
                               "--set-phone", "jan", "+48600900900"])
            self.assertEqual(result, 0)
            self.assertNotIn("600900900", output.getvalue())
            loaded = AddressBook.load(path)
            self.assertEqual(loaded.get("jan").phone, "+48600900900")
            self.assertEqual(loaded.get("jan").network_id,
                             "pager:1234567")

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = main(["--address-book", str(path),
                               "--set-phone", "armani", "usun"])
            self.assertEqual(result, 0)
            self.assertIsNone(AddressBook.load(path).self_user.phone)

            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main(["--address-book", str(path),
                          "--set-network-id", "jan",
                          "phone:+48600900900"])


class PhoneTelemetryTests(unittest.TestCase):
    def tearDown(self):
        set_telemetry(Telemetry())

    def test_phone_never_in_telemetry(self):
        self.assertNotIn("phone", ALLOWED_ATTRIBUTE_KEYS)
        clean = sanitize_attributes({
            "outcome": "sent", "phone": BAKITA_PHONE,
            "phone_number": BAKITA_PHONE, "msisdn": BAKITA_PHONE,
        })
        self.assertEqual(clean, {"outcome": "sent"})

        records = []
        telemetry = Telemetry(enabled=True, sink=records.append)
        book = make_book()
        book.set_phone("jan", "+48600900900")
        session = Communicator(
            address_book=book, peer_user_id="bakita",
            listen_port=0, passphrase="test-haslo-dlugie",
            telemetry=telemetry)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                session.initiate_call()
                session.send_thought("mysl testowa")
                session.end_call()
        finally:
            session.sock.close()
        self.assertTrue(records)
        blob = repr(records)
        self.assertNotIn(BAKITA_PHONE, blob)
        self.assertNotIn("600100200", blob)
        self.assertNotIn("600900900", blob)
        for record in records:
            for key in record["attributes"]:
                self.assertIn(key, ALLOWED_ATTRIBUTE_KEYS)


NEW_ID_TYPES = ("pager", "flex", "twotone", "aprs", "meshtastic",
                "lora", "bluetooth", "zigbee", "thread", "nfc",
                "rfid", "xcap")


class IdTypeCatalogTests(unittest.TestCase):
    def test_catalog_examples_are_canonical(self):
        self.assertEqual(list_network_id_types(), ID_TYPE_CATALOG)
        types = [info.type for info in ID_TYPE_CATALOG]
        self.assertEqual(len(types), len(set(types)))
        for info in ID_TYPE_CATALOG:
            self.assertEqual(normalize_network_id(info.example),
                             info.example, info.type)
            self.assertEqual(network_id_type(info.example),
                             info.type, info.type)
            self.assertEqual(is_primary_network_id(info.example),
                             info.primary, info.type)
            self.assertLessEqual(
                len(info.example.encode("ascii")),
                NETWORK_ID_BYTES, info.type)
            for alias in info.aliases:
                raw = alias + ":" + info.example.split(":", 1)[1]
                if info.type == "meshtastic":
                    raw = alias + ":" + info.example.split(":", 1)[1]
                self.assertEqual(network_id_type(raw), info.type,
                                 raw)
        for kind in NEW_ID_TYPES:
            self.assertIn(kind, types)
        # tylko telefon jest alternatywny
        self.assertEqual(
            [i.type for i in ID_TYPE_CATALOG if not i.primary],
            ["phone", "msisdn"])

    def test_catalog_in_help_and_cli(self):
        help_text = network_id_types_help_text()
        for info in ID_TYPE_CATALOG:
            self.assertIn(info.type, help_text)
            self.assertIn(info.example, help_text)
        self.assertIn("pager", command_help_text())
        self.assertIn("meshtastic", command_help_text())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--list-id-types"]), 0)
        self.assertIn("xcap:armani@example.org", output.getvalue())
        self.assertIn("pager:1234567", output.getvalue())


class NewIdTypeNormalizationTests(unittest.TestCase):
    VALID = {
        "pager:1234567": "pager:1234567",
        "capcode:0123456": "pager:0123456",
        "flex:1234567": "flex:1234567",
        "flex:0123456789": "flex:0123456789",
        "twotone:871-1050": "twotone:871-1050",
        "twotone:871.5-1050.2": "twotone:871.5-1050.2",
        "twotone:871.0-1050.0": "twotone:871-1050",
        "twotone:250-3500": "twotone:250-3500",
        "aprs:SP3ABC-9": "aprs:SP3ABC-9",
        "aprs:sp3abc-09": "aprs:SP3ABC-9",
        "aprs:SP3ABC": "aprs:SP3ABC",
        "aprs:SP3ABC-0": "aprs:SP3ABC-0",
        "aprs:SP3ABC-15": "aprs:SP3ABC-15",
        "meshtastic:!a1b2c3d4": "meshtastic:!a1b2c3d4",
        "meshtastic:A1B2C3D4": "meshtastic:!a1b2c3d4",
        "lora:0011223344556677": "lora:0011223344556677",
        "deveui:00:11:22:33:44:55:66:77": "lora:0011223344556677",
        "lora:00-11-22-33-44-55-66-77": "lora:0011223344556677",
        "bluetooth:AA:BB:CC:DD:EE:FF": "bluetooth:AA:BB:CC:DD:EE:FF",
        "ble:aa-bb-cc-dd-ee-ff": "bluetooth:AA:BB:CC:DD:EE:FF",
        "zigbee:00124b0001abcdef": "zigbee:00124B0001ABCDEF",
        "thread:00124B0001ABCDEF": "thread:00124B0001ABCDEF",
        "nfc:04A1B2C3": "nfc:04A1B2C3",
        "nfc:04a1b2c3d4e5f6": "nfc:04A1B2C3D4E5F6",
        "nfc:04A1B2C3D4E5F6071829": "nfc:04A1B2C3D4E5F6071829",
        "rfid:3014257BF7194E4000000001":
            "rfid:3014257BF7194E4000000001",
        "rfid:3014257bf7194e40": "rfid:3014257BF7194E40",
        "rfid:3014257BF7194E4000000001AABBCCDD":
            "rfid:3014257BF7194E4000000001AABBCCDD",
        "xcap:armani@example.org": "xcap:armani@example.org",
        "xcap:Armani@Example.ORG": "xcap:Armani@example.org",
    }

    INVALID = (
        "flex:123456", "flex:12345678901", "flex:12345a7",
        "twotone:871-871", "twotone:871.0-871", "twotone:249-1050",
        "twotone:871-3500.1", "twotone:871.55-1050",
        "twotone:871", "twotone:abc-def",
        "aprs:ABCDEF-9", "aprs:SP3ABC-16", "aprs:SP-9",
        "aprs:SP3ABCDE-9", "aprs:SP3ABC-", "aprs:SP3 ABC-9",
        "meshtastic:!a1b2c3", "meshtastic:!a1b2c3d4e",
        "meshtastic:!a1b2c3dg", "meshtastic:!!a1b2c3d4",
        "lora:00112233445566", "lora:00112233445566778",
        "deveui:ZZ11223344556677",
        "bluetooth:AABBCCDDEEFF", "ble:AA:BB:CC:DD:EE",
        "bluetooth:GG:BB:CC:DD:EE:FF",
        "zigbee:00124B0001ABCDE", "thread:00124B0001ABCDEFF",
        "nfc:04A1B2C3D4", "nfc:04A1B2", "nfc:04A1B2CG",
        "rfid:3014257BF7194E40FF", "rfid:3014",
        "xcap:armani", "xcap:@example.org", "xcap:armani@",
        "xcap:armani@example..org", "xcap:ar mani@example.org",
        "xcap:" + "a" * 30 + "@example.org",
    )

    def test_valid_formats_canonical_primary(self):
        for raw, canonical in self.VALID.items():
            self.assertEqual(normalize_network_id(raw), canonical,
                             raw)
            kind = canonical.split(":", 1)[0]
            self.assertEqual(network_id_type(raw), kind, raw)
            self.assertTrue(is_primary_network_id(raw), raw)
            self.assertLessEqual(len(canonical.encode("ascii")),
                                 NETWORK_ID_BYTES, raw)

    def test_invalid_formats_rejected(self):
        for raw in self.INVALID:
            with self.assertRaises(ValueError, msg=raw):
                normalize_network_id(raw)

    def test_existing_radio_satellite_iot_are_primary(self):
        for raw in ("sip:armani@pbx.local", "p25:1234567",
                    "mdc1200:1A2B", "fleetsync:100-1234",
                    "nxdn:1234", "dmr:2601234",
                    "satphone:+881612345678",
                    "iridium:+881612345678",
                    "globalstar:+881812345678",
                    "inmarsat:+870123456789",
                    "thuraya:+882161234567", "isn:123456789",
                    "esn:A1B2C3D4", "meid:A1000012345678",
                    "mqtt:broker.local", "coap:czujnik.local",
                    "rtsp:kamera.local/stream1",
                    "onvif:kamera.local", "modbus:plc.local/1",
                    "bacnet:sterownik.local/1234",
                    "upnp:router.local", "telnet:urzadzenie.local"):
            self.assertTrue(is_primary_network_id(raw), raw)

    def test_new_types_work_without_phone(self):
        examples = {info.type: info.example
                    for info in ID_TYPE_CATALOG}
        for kind in NEW_ID_TYPES:
            user = UserProfile(id="jan", display_name="Jan",
                               relation=Relation.FRIEND,
                               network_id=examples[kind])
            self.assertEqual(user.network_id, examples[kind], kind)
            self.assertIsNone(user.phone, kind)


def make_typed_book():
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01"},
        "users": [
            {"id": "jan", "display_name": "Jan",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59995,
             "network_id": "pager:1234567"},
            {"id": "zofia", "display_name": "Zofia",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59996,
             "network_id": "aprs:SP3ABC-9"},
            {"id": "marek", "display_name": "Marek",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59997,
             "network_id": "meshtastic:!a1b2c3d4"},
            {"id": "piotr", "display_name": "Piotr",
             "relation": "friend", "enabled": True,
             "address": "127.0.0.1", "port": 59998,
             "network_id": "flex:7654321"},
            {"id": "ola", "display_name": "Ola",
             "relation": "acquaintance", "enabled": True,
             "address": "127.0.0.1", "port": 59999,
             "network_id": "bluetooth:AA:BB:CC:DD:EE:FF"},
        ],
    })


class TypedIdBookTests(unittest.TestCase):
    def test_capcode_contact_works_like_mac(self):
        book = make_typed_book()
        self.assertIsNone(book.get("jan").phone)
        for selector in ("jan", "pager:1234567", "capcode:1234567"):
            self.assertEqual(book.require_friend(selector).id,
                             "jan", selector)
            self.assertEqual(
                [u.id for u in book.resolve_selection(selector)],
                ["jan"], selector)
        self.assertEqual(book.find_by_network_id("capcode:1234567").id,
                         "jan")

    def test_find_and_resolve_by_various_types(self):
        book = make_typed_book()
        cases = {
            "aprs:sp3abc-9": "zofia",
            "meshtastic:a1b2c3d4": "marek",
            "meshtastic:!A1B2C3D4": "marek",
            "flex:7654321": "piotr",
            "ble:aa:bb:cc:dd:ee:ff": "ola",
        }
        for selector, user_id in cases.items():
            self.assertEqual(
                book.find_by_network_id(selector).id, user_id,
                selector)
        for selector in ("aprs:SP3ABC-9", "meshtastic:!a1b2c3d4",
                         "flex:7654321"):
            friend = book.require_friend(selector)
            self.assertEqual(
                [u.id for u in book.resolve_selection(selector)],
                [friend.id], selector)

    def test_stranger_with_capcode_or_other_id_no_connection(self):
        book = make_typed_book()
        for selector in ("pager:9999999", "capcode:9999999",
                         "aprs:SP9XYZ-1", "meshtastic:!deadbeef",
                         "bluetooth:11:22:33:44:55:66",
                         "flex:1111111", "xcap:obcy@example.org"):
            with self.assertRaises(PermissionError, msg=selector):
                book.require_friend(selector)
            with self.assertRaises(PermissionError, msg=selector):
                book.resolve_selection(selector)
        # znany adres, ale nie friend: też odmowa
        with self.assertRaises(PermissionError):
            book.require_friend("bluetooth:AA:BB:CC:DD:EE:FF")

    def test_typed_id_not_in_telemetry(self):
        records = []
        telemetry = Telemetry(enabled=True, sink=records.append)
        session = Communicator(
            address_book=make_typed_book(), peer_user_id="jan",
            listen_port=0, passphrase="test-haslo-dlugie",
            telemetry=telemetry)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                session.initiate_call()
                session.end_call()
        finally:
            session.sock.close()
            set_telemetry(Telemetry())
        blob = repr(records)
        self.assertNotIn("1234567", blob)
        self.assertNotIn("pager", blob)


if __name__ == "__main__":
    unittest.main()
