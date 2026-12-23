"""Testy chatbota (chatbot.py): bot, nie człowiek i nie znajomy.

Fałszywy backend, bez sieci i bez prawdziwego klucza. Zasady:
domyślnie wyłączony, włącza tylko właściciel, bot nie pisze
pierwszy, odpowiedź oznaczona jako chatbot głosem systemowym,
bramka zgody nadawcy na dokładnie tę wiadomość, historia tylko
w sesji i czyszczona przy wyłączeniu, klucz nigdy w statusie.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chatbot import (  # noqa: E402
    CHATBOT_ID, CHATBOT_LABEL, ChatbotError, ChatbotSession,
    FakeChatbotBackend, OllamaBackend, OpenAICompatibleBackend,
    backend_from_env,
)
from communicator import (  # noqa: E402
    AddressBook, Communicator, ParsedCommand, Relation,
    parse_thought_command,
)
from gui import GuiBackend  # noqa: E402
from sender_consent import ConsentDenied, SenderConsentGate  # noqa: E402

PASS = "test-haslo-dlugie"


def make_book(extra_users=()):
    users = [{
        "id": "bakita", "display_name": "Bakita", "relation": "friend",
        "enabled": True, "address": "127.0.0.1", "port": 59993,
        "network_id": "02:00:00:00:00:02",
    }]
    users.extend(extra_users)
    return AddressBook.from_dict({
        "admin_id": "armani",
        "self": {"id": "armani", "display_name": "Armani",
                 "network_id": "02:00:00:00:00:01"},
        "users": users,
    })


def token_for(gate, text):
    return gate.issue_explicit("chatbot", peer_id=CHATBOT_ID,
                               payload=text)


class ChatbotSessionTests(unittest.TestCase):
    def test_disabled_by_default_and_never_writes_first(self):
        backend = FakeChatbotBackend()
        session = ChatbotSession(backend=backend)
        self.assertFalse(session.enabled)
        gate = SenderConsentGate()
        with self.assertRaises(PermissionError):
            session.ask("cześć", consent_gate=gate,
                        consent_token=token_for(gate, "cześć"))
        # Bot nie pisze pierwszy: bez ask nie ma wywołań backendu.
        self.assertEqual(backend.calls, [])
        self.assertEqual(session.history(), [])

    def test_reply_labelled_as_bot_system_voice(self):
        backend = FakeChatbotBackend("Nudno? Pogadajmy.")
        session = ChatbotSession(backend=backend)
        warning = session.enable()
        self.assertIn("bot, nie człowiek", warning)
        gate = SenderConsentGate()
        reply = session.ask("nudzi mi się", consent_gate=gate,
                            consent_token=token_for(gate,
                                                    "nudzi mi się"))
        self.assertTrue(reply.is_bot)
        self.assertEqual(reply.label, CHATBOT_LABEL)
        self.assertEqual(reply.voice, "system_tts")
        self.assertTrue(reply.formatted().startswith(CHATBOT_LABEL))
        # Backend dostał tylko system prompt + tę wiadomość:
        # bez książki, lokalizacji i innych rozmów.
        sent = backend.calls[0]
        self.assertEqual([m["role"] for m in sent],
                         ["system", "user"])
        self.assertEqual(sent[1]["content"], "nudzi mi się")

    def test_consent_gate_blocks_without_explicit_token(self):
        backend = FakeChatbotBackend()
        session = ChatbotSession(backend=backend)
        session.enable()
        gate = SenderConsentGate()
        with self.assertRaises(ConsentDenied):
            session.ask("cześć", consent_gate=gate, consent_token=None)
        # Token na inną treść też nie przechodzi.
        with self.assertRaises(ConsentDenied):
            session.ask("inna treść", consent_gate=gate,
                        consent_token=token_for(gate, "cześć"))
        self.assertEqual(backend.calls, [])
        # zgoda wylacz unieważnia token wydany wcześniej.
        token = token_for(gate, "cześć")
        gate.disable()
        with self.assertRaises(ConsentDenied):
            session.ask("cześć", consent_gate=gate,
                        consent_token=token)
        self.assertEqual(backend.calls, [])

    def test_history_only_in_session_cleared_on_disable(self):
        session = ChatbotSession(backend=FakeChatbotBackend())
        session.enable()
        gate = SenderConsentGate()
        session.ask("raz", consent_gate=gate,
                    consent_token=token_for(gate, "raz"))
        self.assertEqual(len(session.history()), 2)
        session.disable()
        self.assertEqual(session.history(), [])
        self.assertFalse(session.enabled)

    def test_too_long_and_empty_rejected(self):
        session = ChatbotSession(backend=FakeChatbotBackend())
        session.enable()
        gate = SenderConsentGate()
        with self.assertRaises(ValueError):
            session.ask("   ", consent_gate=gate,
                        consent_token=token_for(gate, ""))
        long_text = "x" * 1001
        with self.assertRaises(ValueError):
            session.ask(long_text, consent_gate=gate,
                        consent_token=token_for(gate, long_text))

    def test_unavailable_without_key_clear_reason(self):
        backend, reason = backend_from_env({})
        self.assertIsNone(backend)
        self.assertIn("DEEPSEEK_API_KEY", reason)
        session = ChatbotSession.from_env({})
        self.assertFalse(session.available)
        note = session.enable()
        self.assertIn("niedostępny", note)
        gate = SenderConsentGate()
        with self.assertRaises(ChatbotError):
            session.ask("cześć", consent_gate=gate,
                        consent_token=token_for(gate, "cześć"))

    def test_deepseek_backend_from_env_key_never_in_status(self):
        backend, reason = backend_from_env(
            {"DEEPSEEK_API_KEY": "sk-testowy-klucz"})
        self.assertEqual(reason, "")
        self.assertIsInstance(backend, OpenAICompatibleBackend)
        self.assertEqual(backend.provider, "deepseek")
        self.assertEqual(backend.model, "deepseek-chat")
        self.assertTrue(backend.external)
        session = ChatbotSession(backend=backend)
        self.assertNotIn("sk-testowy-klucz", str(session.status()))
        self.assertNotIn("sk-testowy-klucz", repr(backend))

    def test_openai_compatible_and_ollama_from_env(self):
        backend, _ = backend_from_env({
            "OPENAI_API_KEY": "sk-inny",
            "OPENAI_MODEL": "jakis-model",
            "OPENAI_BASE_URL": "https://example.invalid/v1"})
        self.assertEqual(backend.provider, "openai")
        self.assertEqual(backend.model, "jakis-model")
        backend, _ = backend_from_env(
            {"COMMUNICATOR_CHATBOT_PROVIDER": "ollama"})
        self.assertIsInstance(backend, OllamaBackend)
        self.assertFalse(backend.external)
        backend, reason = backend_from_env(
            {"COMMUNICATOR_CHATBOT_PROVIDER": "deepseek"})
        self.assertIsNone(backend)
        self.assertIn("DEEPSEEK_API_KEY", reason)

    def test_openai_backend_request_shape_with_fake_opener(self):
        seen = {}

        def opener(url, payload, key):
            seen.update(url=url, payload=payload, key=key)
            return {"choices": [{"message": {"content": "odpowiedź"}}]}

        backend = OpenAICompatibleBackend(
            provider="deepseek", api_key="sk-test",
            model="deepseek-chat",
            base_url="https://api.deepseek.com", opener=opener)
        self.assertEqual(
            backend.reply([{"role": "user", "content": "hej"}]),
            "odpowiedź")
        self.assertTrue(seen["url"].endswith("/chat/completions"))
        self.assertEqual(seen["payload"]["model"], "deepseek-chat")
        self.assertEqual(seen["key"], "sk-test")


class ChatbotBookAndCommandTests(unittest.TestCase):
    def test_bot_contact_not_friend_cannot_connect(self):
        book = make_book()
        self.assertIsNone(book.chatbot_contact())
        user = book.set_chatbot_enabled(True)
        self.assertEqual(user.relation, Relation.BOT)
        self.assertTrue(user.is_bot)
        self.assertFalse(user.can_connect)
        self.assertNotIn(user, book.friends())
        with self.assertRaises(PermissionError):
            book.require_friend(CHATBOT_ID)
        # Relacji bota nie da się zmienić na znajomego.
        with self.assertRaises(ValueError):
            book.set_relation(CHATBOT_ID, Relation.FRIEND)
        book.set_chatbot_enabled(False)
        self.assertFalse(book.chatbot_contact().enabled)

    def test_parse_chatbot_commands(self):
        self.assertEqual(parse_thought_command("chatbot wlacz"),
                         ParsedCommand("chatbot", argument="on"))
        self.assertEqual(parse_thought_command("chatbot wylacz"),
                         ParsedCommand("chatbot", argument="off"))
        self.assertEqual(parse_thought_command("chatbot"),
                         ParsedCommand("chatbot", argument="status"))
        self.assertEqual(
            parse_thought_command("wiadomosc do chatbota cześć"),
            ParsedCommand("chatbot_ask", text="cześć"))
        self.assertEqual(
            parse_thought_command("mysl do chatbota nudzi mi się"),
            ParsedCommand("chatbot_ask", text="nudzi mi się"))
        self.assertEqual(parse_thought_command("zadzwon do chatbota"),
                         ParsedCommand("chatbot", argument="on"))
        self.assertEqual(parse_thought_command("chatbot opowiedz żart"),
                         ParsedCommand("chatbot_ask",
                                       text="opowiedz żart"))

    def test_communicator_ask_chatbot_with_fake_backend(self):
        book = make_book()
        session = ChatbotSession(
            backend=FakeChatbotBackend("Jasne, pogadajmy."))
        comm = Communicator(
            address_book=book, peer_user_id="bakita",
            peer=("127.0.0.1", 59993), listen_port=0,
            passphrase=PASS, chatbot=session)
        try:
            # Domyślnie wyłączony: ask odrzucone, backend nietknięty.
            self.assertIsNone(comm.ask_chatbot("cześć"))
            self.assertEqual(session.backend.calls, [])
            comm.set_chatbot_enabled(True)
            self.assertTrue(book.chatbot_contact().enabled)
            reply = comm.ask_chatbot("nudzi mi się")
            self.assertIsNotNone(reply)
            self.assertEqual(reply.label, CHATBOT_LABEL)
            self.assertEqual(len(session.history()), 2)
            # zgoda wylacz czyści historię bota.
            comm.set_sender_consent(False)
            self.assertEqual(session.history(), [])
            comm.set_chatbot_enabled(False)
            self.assertFalse(book.chatbot_contact().enabled)
            self.assertIsNone(comm.ask_chatbot("cześć"))
        finally:
            comm.sock.close()

    def test_gui_chatbot_without_friend_session(self):
        book = make_book()
        backend = GuiBackend(
            book, passphrase=PASS,
            chatbot=ChatbotSession(
                backend=FakeChatbotBackend("Tu chatbot.")))
        self.assertIn("wyłączony", backend.command("chatbot status"))
        self.assertIn("bot, nie człowiek",
                      backend.command("chatbot wlacz"))
        reply = backend.command("wiadomosc do chatbota cześć")
        self.assertTrue(reply.startswith(CHATBOT_LABEL))
        state = backend.state()
        self.assertTrue(state["chatbot"]["enabled"])
        self.assertTrue(state["chatbot"]["is_bot"])
        self.assertNotIn("sk-", str(state["chatbot"]))
        self.assertIn("wyłączony", backend.command("chatbot wylacz"))
        self.assertEqual(backend.chatbot.history(), [])


if __name__ == "__main__":
    unittest.main()
