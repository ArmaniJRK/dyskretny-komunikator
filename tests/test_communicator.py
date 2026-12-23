import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from communicator import (  # noqa: E402
    PCM_FRAME_BYTES,
    FAKEROOT_PERMISSION,
    ROOT_PERMISSION,
    WRITE_EXTERNAL_STORAGE,
    AddressBook,
    Availability,
    BookMode,
    CallManager,
    CallState,
    Communicator,
    JitterBuffer,
    PacketCipher,
    Relation,
    ReplayWindow,
    UserProfile,
    VoicePacket,
    auto_login,
    example_address_book,
    generate_auth_token,
    derive_masked_network_id,
    generate_masked_mac,
    is_valid_masked_network_id,
    import_contacts,
    is_masked_mac,
    parse_contacts_file,
    save_session,
    verify_auth_token,
    incoming_call_announcement,
    main,
    ParsedCommand,
    make_bell_pcm,
    normalize_network_id,
    parse_control,
    parse_thought_command,
    peek_sender_id,
    resolve_command,
    rms_level,
)

PASSPHRASE = "haslo-testowe-123"
PCM = b"\x10\x00" * (PCM_FRAME_BYTES // 2)


class AddressBookTests(unittest.TestCase):
    def setUp(self):
        self.book = example_address_book()

    def test_friend_can_connect(self):
        self.assertTrue(self.book.can_connect("jan"))
        self.assertEqual(self.book.require_friend("jan").display_name, "Jan")

    def test_acquaintance_cannot_connect(self):
        self.assertFalse(self.book.can_connect("ewa"))
        with self.assertRaises(PermissionError):
            self.book.require_friend("ewa")

    def test_blocked_cannot_connect(self):
        self.assertFalse(self.book.can_connect("spam"))
        with self.assertRaises(PermissionError):
            self.book.require_friend("spam")

    def test_unknown_user_cannot_connect(self):
        self.assertFalse(self.book.can_connect("nieznajomy"))
        with self.assertRaises(PermissionError):
            self.book.require_friend("nieznajomy")

    def test_self_cannot_connect_to_self(self):
        with self.assertRaises(PermissionError):
            self.book.require_friend("armani")

    def test_disabled_friend_cannot_connect(self):
        book = AddressBook.from_dict({
            "self": {"id": "armani", "display_name": "Armani"},
            "users": [{
                "id": "jan", "display_name": "Jan", "relation": "friend",
                "address": "192.168.1.20", "enabled": False,
            }],
        })
        self.assertFalse(book.can_connect("jan"))
        with self.assertRaises(PermissionError):
            book.require_friend("jan")

    def test_duplicate_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            AddressBook.from_dict({
                "self": {"id": "armani"},
                "users": [
                    {"id": "jan", "relation": "friend"},
                    {"id": "jan", "relation": "friend"},
                ],
            })


class AddressBookManagementTests(unittest.TestCase):
    def test_add_and_remove_user_freely(self):
        book = example_address_book()
        book.add_user(UserProfile(
            id="zofia", display_name="Zofia", relation=Relation.FRIEND,
            address="192.168.1.30"))
        self.assertTrue(book.can_connect("zofia"))
        removed = book.remove_user("zofia")
        self.assertEqual(removed.display_name, "Zofia")
        self.assertIsNone(book.get("zofia"))
        self.assertFalse(book.can_connect("zofia"))

    def test_add_duplicate_needs_replace(self):
        book = example_address_book()
        with self.assertRaises(ValueError):
            book.add_user(UserProfile(
                id="jan", display_name="Jan 2", relation=Relation.BLOCKED))
        book.add_user(UserProfile(
            id="jan", display_name="Jan 2", relation=Relation.BLOCKED),
            replace=True)
        self.assertFalse(book.can_connect("jan"))

    def test_cannot_remove_self_or_unknown(self):
        book = example_address_book()
        with self.assertRaises(ValueError):
            book.remove_user("armani")
        with self.assertRaises(ValueError):
            book.remove_user("nieznajomy")

    def test_set_relation_promotes_and_demotes(self):
        book = example_address_book()
        self.assertFalse(book.can_connect("ewa"))
        book.set_relation("ewa", Relation.FRIEND)
        self.assertTrue(book.can_connect("ewa"))
        book.set_relation("ewa", Relation.BLOCKED)
        self.assertFalse(book.can_connect("ewa"))

    def test_save_and_load_roundtrip(self):
        book = example_address_book()
        book.add_user(UserProfile(
            id="zofia", display_name="Zofia Żak", relation=Relation.FRIEND,
            address="192.168.1.30", passphrase_env="HASLO_ZOFIA"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "address_book.json"
            book.save(path)
            loaded = AddressBook.load(path)
        self.assertEqual(loaded.self_user.id, "armani")
        self.assertTrue(loaded.can_connect("zofia"))
        self.assertEqual(loaded.get("zofia").display_name, "Zofia Żak")
        self.assertEqual(loaded.get("zofia").passphrase_env, "HASLO_ZOFIA")

    def test_cli_add_set_relation_and_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "address_book.json")
            example_address_book().save(path)
            self.assertEqual(main([
                "--address-book", path, "--add-user", "zofia",
                "--display-name", "Zofia", "--relation", "friend",
                "--address", "192.168.1.30"]), 0)
            self.assertTrue(AddressBook.load(path).can_connect("zofia"))
            self.assertEqual(main([
                "--address-book", path,
                "--set-relation", "zofia", "blocked"]), 0)
            self.assertFalse(AddressBook.load(path).can_connect("zofia"))
            self.assertEqual(main([
                "--address-book", path, "--remove-user", "zofia"]), 0)
            self.assertIsNone(AddressBook.load(path).get("zofia"))

    def test_cli_creates_new_book_with_self(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "nowa.json")
            self.assertEqual(main([
                "--address-book", path, "--self-id", "armani",
                "--self-name", "Armani", "--add-user", "jan",
                "--relation", "friend", "--address", "192.168.1.20"]), 0)
            book = AddressBook.load(path)
            self.assertEqual(book.self_user.display_name, "Armani")
            self.assertTrue(book.can_connect("jan"))

    def test_announcement_says_who_is_calling(self):
        user = example_address_book().get("jan")
        text = incoming_call_announcement(user)
        self.assertIn("Jan", text)
        self.assertIn("jan", text)
        self.assertIn("odbierz", text)


class CommandAliasTests(unittest.TestCase):
    def test_mental_command_aliases(self):
        self.assertEqual(resolve_command("polacz2user"), "c")
        self.assertEqual(resolve_command("odbierz"), "a")
        self.assertEqual(resolve_command("odrzuć"), "r")
        self.assertEqual(resolve_command("rozlacz"), "e")
        self.assertEqual(resolve_command("dnd"), "d")
        self.assertEqual(resolve_command("nadaj"), "")
        self.assertEqual(resolve_command("koniec"), "q")

    def test_aliases_ignore_case_diacritics_and_spaces(self):
        self.assertEqual(resolve_command("  POLACZ2USER "), "c")
        self.assertEqual(resolve_command("połącz 2 user"), "c")
        self.assertEqual(resolve_command("Odbierz!"), "a")
        self.assertEqual(resolve_command("ODRZUĆ"), "r")
        self.assertEqual(resolve_command("rozłącz"), "e")
        self.assertEqual(resolve_command("nie przeszkadzać"), "d")

    def test_letters_and_enter_still_work(self):
        for letter in "care dq".replace(" ", ""):
            self.assertEqual(resolve_command(letter), letter)
        self.assertEqual(resolve_command(""), "")
        self.assertEqual(resolve_command("   "), "")

    def test_unknown_command_is_none(self):
        self.assertIsNone(resolve_command("halo"))
        self.assertIsNone(resolve_command("polacz2admin"))

    def test_call_command_with_target(self):
        users = example_address_book().users.values()
        self.assertEqual(
            parse_thought_command("zadzwon do bakita", users),
            ParsedCommand("c", target_id="bakita"))
        self.assertEqual(
            parse_thought_command("zadzwoń do Bakity", users),
            ParsedCommand("c", target_id="bakita"))
        self.assertEqual(
            parse_thought_command("polacz2user jan", users),
            ParsedCommand("c", target_id="jan"))

    def test_call_to_stranger_keeps_target_for_refusal(self):
        users = example_address_book().users.values()
        parsed = parse_thought_command("zadzwon do nieznajomego", users)
        self.assertEqual(parsed.command, "c")
        self.assertIsNotNone(parsed.target_id)
        self.assertFalse(
            example_address_book().can_connect(parsed.target_id))

    def test_book_mode_commands(self):
        self.assertEqual(parse_thought_command("ksiazka"),
                         ParsedCommand("book"))
        self.assertEqual(parse_thought_command("książka"),
                         ParsedCommand("book"))
        self.assertEqual(parse_thought_command("wyjdz"),
                         ParsedCommand("exit_book"))
        self.assertEqual(
            parse_thought_command("dodaj zofia Zofia Nowak znajomy"),
            ParsedCommand("add_user", target_id="zofia",
                          text="Zofia Nowak", argument="friend"))
        self.assertEqual(parse_thought_command("add_user=zofia").command,
                         "add_user")
        self.assertEqual(parse_thought_command("usuń zofia"),
                         ParsedCommand("remove_user", target_id="zofia"))
        self.assertEqual(parse_thought_command("remove_user=zofia").command,
                         "remove_user")
        self.assertEqual(
            parse_thought_command("dodaj adres zofia 02:00:00:00:00:07"),
            ParsedCommand("add_network_id", target_id="zofia",
                          text="02:00:00:00:00:07"))
        self.assertEqual(
            parse_thought_command(
                "add_USER_network_id=zofia=02:00:00:00:00:07").command,
            "add_network_id")

    def test_book_commands_require_entering_book(self):
        mode = BookMode()
        for command in ("c", "add_user", "remove_user", "add_network_id"):
            self.assertIsNotNone(mode.blocked_hint(command))
        # Komendy rozmowy działają zawsze.
        for command in ("a", "r", "e", "d", "say", "q"):
            self.assertIsNone(mode.blocked_hint(command))
        mode.enter()
        for command in ("c", "add_user", "remove_user", "add_network_id"):
            self.assertIsNone(mode.blocked_hint(command))
        mode.exit()
        self.assertIsNotNone(mode.blocked_hint("c"))

    def test_say_command_keeps_text(self):
        self.assertEqual(
            parse_thought_command("powiedz cześć, tu Armani"),
            ParsedCommand("say", text="cześć, tu Armani"))


class NetworkIdTests(unittest.TestCase):
    def test_mac_and_ip_normalization(self):
        self.assertEqual(normalize_network_id("aa-bb-cc-dd-ee-ff"),
                         "AA:BB:CC:DD:EE:FF")
        self.assertEqual(normalize_network_id("192.168.1.50"),
                         "192.168.1.50")
        self.assertEqual(normalize_network_id("2001:0db8::1"), "2001:db8::1")
        with self.assertRaises(ValueError):
            normalize_network_id("nie-adres")

    def test_root_can_modify_network_id(self):
        book = example_address_book()
        self.assertTrue(book.self_user.has_permission(ROOT_PERMISSION))
        self.assertTrue(
            book.self_user.has_permission(WRITE_EXTERNAL_STORAGE))
        updated = book.set_network_id("bakita", "02:00:00:00:00:42")
        self.assertEqual(updated.network_id, "02:00:00:00:00:42")

    def test_everyone_adds_addresses_freely_in_own_system(self):
        # Jan jest właścicielem/rootem tylko we własnym systemie
        # (u siebie jest tym "Armanim") i swobodnie zarządza
        # adresami we własnej książce.
        book = AddressBook.from_dict({
            "self": {"id": "jan", "display_name": "Jan",
                     "network_id": "02:00:00:00:00:03"},
            "users": [{"id": "bakita", "relation": "friend",
                       "address": "192.168.1.24",
                       "network_id": "02:00:00:00:00:02"}],
        })
        self.assertTrue(book.self_user.has_root_permissions)
        self.assertTrue(book.self_user.has_permission(ROOT_PERMISSION))
        self.assertEqual(book.admin_id, "jan")
        updated = book.set_network_id("bakita", "02:00:00:00:00:42")
        self.assertEqual(updated.network_id, "02:00:00:00:00:42")
        added = book.add_user(UserProfile(
            id="zofia", display_name="Zofia", relation=Relation.FRIEND,
            network_id="02:00:00:00:00:43"))
        self.assertEqual(added.network_id, "02:00:00:00:00:43")

    def test_foreign_entry_with_root_has_no_power(self):
        # Cudzy wpis z ROOT_PERMISSION w książce właściciela
        # lokalnego jest odrzucany i nie daje żadnej władzy.
        stranger = UserProfile(
            id="bakita", display_name="Bakita",
            relation=Relation.FRIEND,
            permissions=(ROOT_PERMISSION, WRITE_EXTERNAL_STORAGE))
        self.assertFalse(stranger.has_root_permissions)
        self.assertFalse(stranger.has_owner_permissions)
        with self.assertRaises(ValueError):
            AddressBook.from_dict({
                "self": {"id": "armani", "network_id": "02:00:00:00:00:01",
                         "permissions": [ROOT_PERMISSION,
                                         WRITE_EXTERNAL_STORAGE]},
                "admin_id": "armani",
                "users": [{"id": "bakita", "relation": "friend",
                           "network_id": "02:00:00:00:00:02",
                           "permissions": [ROOT_PERMISSION,
                                           WRITE_EXTERNAL_STORAGE]}],
            })

    def test_no_admin_transfer_local_owner_root(self):
        book = example_address_book()
        self.assertTrue(book.self_user.has_root_permissions)
        # Nie ma przekazywania administracji ani globalnego roota.
        with self.assertRaises(PermissionError):
            book.set_admin("bakita")
        jan_book = AddressBook.from_dict({
            "self": {"id": "jan", "display_name": "Jan",
                     "network_id": "02:00:00:00:00:03"},
            "users": []})
        with self.assertRaises(PermissionError):
            jan_book.set_admin("armani")

    def test_local_owner_has_root_in_own_system(self):
        # Każdy użytkownik jest u siebie tym "Armanim": właściciel
        # lokalny (self_user) ma prawdziwe ROOT_PERMISSION tylko
        # we własnym systemie, niezależnie od id.
        armani = example_address_book().self_user
        self.assertTrue(armani.has_root_permissions)
        jan_book = AddressBook.from_dict({
            "self": {"id": "jan", "display_name": "Jan",
                     "network_id": "02:00:00:00:00:03"},
            "users": []})
        self.assertTrue(jan_book.self_user.has_root_permissions)
        self.assertTrue(
            jan_book.self_user.has_permission(ROOT_PERMISSION))
        # Historyczne FAKEROOT ze starej książki mapuje się na
        # ROOT właściciela lokalnego.
        legacy_book = AddressBook.from_dict({
            "self": {"id": "zofia", "display_name": "Zofia",
                     "network_id": "02:00:00:00:00:07",
                     "permissions": [FAKEROOT_PERMISSION,
                                     WRITE_EXTERNAL_STORAGE]},
            "users": []})
        self.assertTrue(legacy_book.self_user.has_root_permissions)
        self.assertIn(ROOT_PERMISSION,
                      legacy_book.self_user.permissions)
        self.assertNotIn(FAKEROOT_PERMISSION,
                         legacy_book.self_user.permissions)

    def test_remote_settings_commands_are_rejected(self):
        # Obcy nie ingeruje w cudzą książkę/system: protokół przyjmuje
        # tylko komunikaty połączenia i wiadomości.
        for forbidden in ("set_network_id", "set_admin", "add_user",
                          "remove_user", "set_relation"):
            payload = (f'{{"type": "{forbidden}", "call_id": "x",'
                       ' "from": "bakita", "to": "armani"}').encode()
            packet = VoicePacket(b"12345678", 1, 0, payload, kind=1)
            with self.assertRaises(ValueError):
                parse_control(packet)

    def test_network_id_must_be_unique(self):
        book = example_address_book()
        with self.assertRaises(ValueError):
            book.set_network_id("bakita", "02:00:00:00:00:03")  # adres Jana
        self.assertEqual(book.get("bakita").network_id,
                         "02:00:00:00:00:02")

    def test_packet_carries_network_id_and_mismatch_is_rejected(self):
        communicator = Communicator(
            address_book=example_address_book(),
            peer_user_id="bakita",
            listen_port=0,
            passphrase=PASSPHRASE,
        )
        try:
            self.assertIsNotNone(communicator.authorized_cipher(
                "bakita", "02:00:00:00:00:02"))
            self.assertIsNone(communicator.authorized_cipher(
                "bakita", "02:00:00:00:00:99"))
        finally:
            communicator.sock.close()


class PacketCipherTests(unittest.TestCase):
    def test_roundtrip_carries_sender_id(self):
        alice = PacketCipher(PASSPHRASE, sender_id="armani")
        bob = PacketCipher(PASSPHRASE, sender_id="jan")
        data = alice.encrypt_frame(3, PCM)
        self.assertEqual(peek_sender_id(data), "armani")
        packet = bob.decrypt_packet(data)
        self.assertEqual(packet.sequence, 3)
        self.assertEqual(packet.pcm, PCM)
        self.assertEqual(packet.sender_id, "armani")
        self.assertEqual(packet.session_id, alice.session_id)

    def test_wrong_passphrase_is_rejected(self):
        alice = PacketCipher(PASSPHRASE, sender_id="armani")
        eve = PacketCipher("inne-haslo-12345", sender_id="ewa")
        with self.assertRaises(ValueError):
            eve.decrypt_packet(alice.encrypt_frame(0, PCM))

    def test_tampered_packet_is_rejected(self):
        alice = PacketCipher(PASSPHRASE, sender_id="armani")
        bob = PacketCipher(PASSPHRASE, sender_id="jan")
        data = bytearray(alice.encrypt_frame(0, PCM))
        data[-1] ^= 0xFF
        with self.assertRaises(ValueError):
            bob.decrypt_packet(bytes(data))

    def test_tampered_sender_id_is_rejected(self):
        # Zmiana nadawcy w nagłówku psuje uwierzytelnienie AES-GCM (AAD).
        alice = PacketCipher(PASSPHRASE, sender_id="armani")
        bob = PacketCipher(PASSPHRASE, sender_id="jan")
        data = bytearray(alice.encrypt_frame(0, PCM))
        data[6] = ord("j")  # pierwszy bajt pola nadawcy
        with self.assertRaises(ValueError):
            bob.decrypt_packet(bytes(data))


class CommunicatorAuthorizationTests(unittest.TestCase):
    def test_only_selected_friend_is_authorized(self):
        communicator = Communicator(
            address_book=example_address_book(),
            peer_user_id="jan",
            listen_port=0,
            passphrase=PASSPHRASE,
        )
        try:
            self.assertIsNotNone(communicator.authorized_cipher("jan"))
            self.assertIsNone(communicator.authorized_cipher("ewa"))
            self.assertIsNone(communicator.authorized_cipher("spam"))
            self.assertIsNone(communicator.authorized_cipher("nieznajomy"))
            self.assertIsNone(communicator.authorized_cipher("armani"))
        finally:
            communicator.sock.close()

    def test_switch_peer_only_to_friend(self):
        communicator = Communicator(
            address_book=example_address_book(),
            peer_user_id="jan",
            listen_port=0,
            passphrase=PASSPHRASE,
        )
        try:
            communicator.switch_peer("bakita")
            self.assertEqual(communicator.peer_user.id, "bakita")
            self.assertEqual(communicator.call.peer_id, "bakita")
            with self.assertRaises(PermissionError):
                communicator.switch_peer("ewa")
            with self.assertRaises(PermissionError):
                communicator.switch_peer("nieznajomy")
        finally:
            communicator.sock.close()

    def test_session_with_non_friend_is_refused(self):
        for user_id in ("ewa", "spam", "nieznajomy"):
            with self.assertRaises(PermissionError):
                Communicator(
                    address_book=example_address_book(),
                    peer_user_id=user_id,
                    listen_port=0,
                    passphrase=PASSPHRASE,
                )


class CallManagerTests(unittest.TestCase):
    def test_default_is_disabled_without_audio(self):
        manager = CallManager(peer_id="jan")
        self.assertIs(manager.availability, Availability.DISABLED)
        self.assertIs(manager.state, CallState.IDLE)
        self.assertFalse(manager.audio_allowed)
        self.assertFalse(manager.should_ring)

    def test_incoming_call_rings_and_can_be_accepted(self):
        manager = CallManager(peer_id="jan")
        self.assertEqual(manager.on_invite("c1", now=100.0), "ring")
        self.assertTrue(manager.should_ring)
        self.assertFalse(manager.audio_allowed)
        manager.accept()
        self.assertTrue(manager.audio_allowed)
        self.assertFalse(manager.should_ring)

    def test_bell_rings_in_dnd_mode(self):
        manager = CallManager(peer_id="jan",
                              availability=Availability.DND)
        self.assertEqual(manager.on_invite("c1", now=100.0), "ring")
        self.assertTrue(manager.should_ring)
        self.assertLess(manager.availability.bell_volume,
                        Availability.DISABLED.bell_volume)
        self.assertGreater(manager.availability.bell_interval_seconds,
                           Availability.DISABLED.bell_interval_seconds)

    def test_incoming_call_can_be_rejected(self):
        manager = CallManager(peer_id="jan")
        manager.on_invite("c1", now=100.0)
        self.assertEqual(manager.reject(), "c1")
        self.assertIs(manager.state, CallState.IDLE)
        self.assertFalse(manager.should_ring)

    def test_any_user_can_initiate_and_end(self):
        caller = CallManager(peer_id="jan")
        call_id = caller.initiate(now=100.0)
        self.assertIs(caller.state, CallState.CALLING)
        self.assertTrue(caller.on_accept(call_id))
        self.assertTrue(caller.audio_allowed)
        self.assertEqual(caller.end(), call_id)
        self.assertIs(caller.state, CallState.IDLE)

    def test_remote_side_can_end_or_reject(self):
        caller = CallManager(peer_id="jan")
        call_id = caller.initiate(now=100.0)
        self.assertTrue(caller.on_remote_end(call_id))
        self.assertIs(caller.state, CallState.IDLE)

    def test_end_works_while_ringing_and_calling(self):
        ringing = CallManager(peer_id="jan")
        ringing.on_invite("c1", now=100.0)
        self.assertEqual(ringing.end(), "c1")
        calling = CallManager(peer_id="jan")
        call_id = calling.initiate(now=100.0)
        self.assertEqual(calling.end(), call_id)

    def test_ringing_times_out_back_to_disabled(self):
        manager = CallManager(peer_id="jan", ring_timeout_seconds=30.0)
        manager.on_invite("c1", now=100.0)
        self.assertIsNone(manager.tick(now=129.0))
        self.assertEqual(manager.tick(now=131.0), "timeout")
        self.assertIs(manager.state, CallState.IDLE)
        self.assertFalse(manager.should_ring)

    def test_second_invite_while_connected_is_busy(self):
        manager = CallManager(peer_id="jan")
        manager.on_invite("c1", now=100.0)
        manager.accept()
        self.assertEqual(manager.on_invite("c2", now=110.0), "busy")
        self.assertEqual(manager.on_invite("c1", now=110.0), "accept_again")

    def test_control_packet_roundtrip(self):
        alice = PacketCipher(PASSPHRASE, sender_id="armani")
        bob = PacketCipher(PASSPHRASE, sender_id="jan")
        data = alice.encrypt_control(0, {
            "type": "invite", "call_id": "abc",
            "from": "armani", "to": "jan",
        })
        packet = bob.decrypt_packet(data)
        self.assertEqual(parse_control(packet)["type"], "invite")
        self.assertEqual(packet.sender_id, "armani")

    def test_bell_pcm_is_audible(self):
        self.assertGreater(rms_level(make_bell_pcm(volume=0.25)), 0.0)


class BufferTests(unittest.TestCase):
    def test_replay_window_rejects_duplicates(self):
        replay = ReplayWindow()
        packet = VoicePacket(b"12345678", 5, 0, PCM, sender_id="jan")
        self.assertTrue(replay.accept(packet))
        self.assertFalse(replay.accept(packet))

    def test_jitter_buffer_reorders_packets(self):
        jitter = JitterBuffer(max_packets=5)
        session = b"12345678"
        self.assertEqual(
            [p.sequence for p in jitter.push(VoicePacket(session, 0, 0, PCM))],
            [0],
        )
        self.assertEqual(jitter.push(VoicePacket(session, 2, 0, PCM)), [])
        self.assertEqual(
            [p.sequence for p in jitter.push(VoicePacket(session, 1, 0, PCM))],
            [1, 2],
        )

    def test_jitter_buffer_skips_long_gap(self):
        jitter = JitterBuffer(max_packets=2)
        session = b"12345678"
        jitter.push(VoicePacket(session, 0, 0, PCM))
        jitter.push(VoicePacket(session, 5, 0, PCM))
        jitter.push(VoicePacket(session, 6, 0, PCM))
        ready = jitter.push(VoicePacket(session, 7, 0, PCM))
        self.assertEqual([p.sequence for p in ready], [5, 6, 7])


class AudioHelperTests(unittest.TestCase):
    def test_rms_of_silence_is_zero(self):
        self.assertEqual(rms_level(b"\x00\x00" * 320), 0.0)

    def test_rms_of_signal_is_positive(self):
        self.assertGreater(rms_level(PCM), 0.0)


if __name__ == "__main__":
    unittest.main()


class AuthTokenTests(unittest.TestCase):
    def _book(self):
        return AddressBook(
            self_user=UserProfile(
                id="armani", display_name="Armani", relation=Relation.SELF,
                permissions=(ROOT_PERMISSION, WRITE_EXTERNAL_STORAGE)),
            users={}, admin_id="armani")

    def test_generated_token_is_lifetime_and_only_hash_is_stored(self):
        book = self._book()
        updated, token = generate_auth_token(book.self_user)
        self.assertEqual(updated.token_lease, "lifetime")
        self.assertNotIn(token, json.dumps(updated.to_dict()))
        self.assertTrue(verify_auth_token(updated, token))
        self.assertFalse(verify_auth_token(updated, "zly-token"))
        self.assertFalse(verify_auth_token(updated, None))

    def test_auto_login_from_saved_session(self):
        import tempfile
        book = self._book()
        updated, token = generate_auth_token(book.self_user)
        book = dataclasses.replace(book, self_user=updated)
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "session.json"
            self.assertIsNone(auto_login(book, session))
            save_session("armani", token, session)
            user = auto_login(book, session)
            self.assertIsNotNone(user)
            self.assertEqual(user.id, "armani")
            self.assertTrue(user.has_root_permissions)

    def test_new_token_invalidates_old_one(self):
        book = self._book()
        first, token1 = generate_auth_token(book.self_user)
        second, token2 = generate_auth_token(first)
        self.assertFalse(verify_auth_token(second, token1))
        self.assertTrue(verify_auth_token(second, token2))


class ImportContactsTests(unittest.TestCase):
    def test_import_vcard_with_source(self):
        import tempfile
        book = example_address_book()
        with tempfile.TemporaryDirectory() as tmp:
            vcf = Path(tmp) / "kontakty.vcf"
            vcf.write_text("BEGIN:VCARD\nFN:Zofia Testowa\n"
                           "TEL:+48111222333\nEND:VCARD\n",
                           encoding="utf-8")
            contacts = parse_contacts_file(vcf)
            added, skipped = import_contacts(book, contacts, "whatsapp")
        self.assertEqual((added, skipped), (1, 0))
        user = book.get("zofia-testowa")
        self.assertEqual(user.source, "whatsapp")
        self.assertEqual(user.relation, Relation.ACQUAINTANCE)
        self.assertFalse(book.can_connect("zofia-testowa"))
        # duplikat jest pomijany
        added, skipped = import_contacts(book, contacts, "signal")
        self.assertEqual((added, skipped), (0, 1))

    def test_import_rejects_unknown_source(self):
        with self.assertRaises(ValueError):
            import_contacts(example_address_book(), [], "myspace")


class StealthMaskingTests(unittest.TestCase):
    def test_masked_mac_is_locally_administered_unicast(self):
        for _ in range(50):
            mac = generate_masked_mac()
            self.assertTrue(is_masked_mac(mac))
            self.assertEqual(normalize_network_id(mac), mac)
        self.assertFalse(is_masked_mac("00:1A:2B:3C:4D:5E"))  # fabryczny
        self.assertFalse(is_masked_mac("192.168.1.10"))

    def test_masked_mac_changes_each_time(self):
        self.assertNotEqual(generate_masked_mac(), generate_masked_mac())


class DogFlagTests(unittest.TestCase):
    """Flaga psów Przypała w książce adresowej komunikatora."""

    def setUp(self):
        self.book = example_address_book()

    def test_flag_any_relation(self):
        # friend, acquaintance i blocked — każdy może dostać flagę psów.
        for user_id in ("jan", "ewa", "spam"):
            user = self.book.set_dog_flag(user_id, True)
            self.assertTrue(user.dog_flag)
        self.assertEqual(
            {u.id for u in self.book.dog_flagged_users()},
            {"jan", "ewa", "spam"})
        # flaga nie zmienia reguły połączenia
        self.assertTrue(self.book.can_connect("jan"))
        self.assertFalse(self.book.can_connect("ewa"))
        self.assertFalse(self.book.can_connect("spam"))

    def test_flag_distance_and_clear(self):
        user = self.book.set_dog_flag("ewa", True, alert_distance_m=300)
        self.assertEqual(user.alert_distance_m, 300)
        self.assertEqual(user.alert_sound, "barking_dogs")
        user = self.book.set_dog_flag("ewa", False)
        self.assertFalse(user.dog_flag)
        self.assertNotIn("ewa",
                         {u.id for u in self.book.dog_flagged_users()})

    def test_flag_unknown_user_rejected(self):
        with self.assertRaises(ValueError):
            self.book.set_dog_flag("nie-ma-takiego", True)

    def test_flag_persists_in_json(self):
        self.book.set_dog_flag("ewa", True, alert_distance_m=180)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.json"
            self.book.save(path)
            loaded = AddressBook.load(path)
        user = loaded.get("ewa")
        self.assertTrue(user.dog_flag)
        self.assertEqual(user.alert_distance_m, 180)

    def test_oznacz_odznacz_commands(self):
        self.assertEqual(
            parse_thought_command("oznacz michal"),
            ParsedCommand("set_dog_flag", target_id="michal"))
        self.assertEqual(
            parse_thought_command("oznacz michal 300"),
            ParsedCommand("set_dog_flag", target_id="michal",
                          argument="300"))
        self.assertEqual(
            parse_thought_command("odznacz michal"),
            ParsedCommand("clear_dog_flag", target_id="michal"))
        # komendy psów działają tylko w książce adresowej
        mode = BookMode()
        self.assertIsNotNone(mode.blocked_hint("set_dog_flag"))
        mode.enter()
        self.assertIsNone(mode.blocked_hint("set_dog_flag"))


class DerivedMaskingTests(unittest.TestCase):
    """Maskowanie pseudonimem z hasła pary: dokładna weryfikacja."""

    def test_both_sides_derive_same_pseudonym(self):
        masked = derive_masked_network_id(PASSPHRASE, "bakita", epoch=100)
        self.assertTrue(is_masked_mac(masked))
        self.assertEqual(
            masked,
            derive_masked_network_id(PASSPHRASE, "bakita", epoch=100))
        # inna epoka / inne hasło / inny nadawca = inny pseudonim
        self.assertNotEqual(
            masked,
            derive_masked_network_id(PASSPHRASE, "bakita", epoch=101))
        self.assertNotEqual(
            masked,
            derive_masked_network_id("inne-haslo", "bakita", epoch=100))
        self.assertNotEqual(
            masked,
            derive_masked_network_id(PASSPHRASE, "jan", epoch=100))

    def test_validity_window_epoch_plus_minus_one(self):
        now = 100 * 3600 + 60
        for epoch in (99, 100, 101):
            masked = derive_masked_network_id(
                PASSPHRASE, "bakita", epoch=epoch)
            self.assertTrue(is_valid_masked_network_id(
                PASSPHRASE, "bakita", masked, now=now))
        old = derive_masked_network_id(PASSPHRASE, "bakita", epoch=98)
        self.assertFalse(is_valid_masked_network_id(
            PASSPHRASE, "bakita", old, now=now))
        # losowy zamaskowany MAC nie przechodzi weryfikacji
        self.assertFalse(is_valid_masked_network_id(
            PASSPHRASE, "bakita", generate_masked_mac(), now=now))

    def test_stealth_accepts_only_derived_pseudonym(self):
        communicator = Communicator(
            address_book=example_address_book(),
            peer_user_id="bakita",
            listen_port=0,
            passphrase=PASSPHRASE,
            stealth=True,
        )
        try:
            masked = derive_masked_network_id(PASSPHRASE, "bakita")
            self.assertIsNotNone(
                communicator.authorized_cipher("bakita", masked))
            # losowy zamaskowany MAC i obcy adres: odrzucone
            self.assertIsNone(communicator.authorized_cipher(
                "bakita", generate_masked_mac()))
            self.assertIsNone(communicator.authorized_cipher(
                "bakita", "02:00:00:00:00:99"))
            # prawdziwy adres z książki nadal działa
            self.assertIsNotNone(communicator.authorized_cipher(
                "bakita", "02:00:00:00:00:02"))
            # własny pseudonim nadawcy jest wyliczony, nie losowy
            self.assertEqual(
                communicator.masked_network_id,
                derive_masked_network_id(PASSPHRASE, "armani"))
        finally:
            communicator.sock.close()
