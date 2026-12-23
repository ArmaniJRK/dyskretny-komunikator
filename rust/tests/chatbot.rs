//! Testy chatbota (bota, nie człowieka): domyślnie
//! wyłączony, nie pisze pierwszy (odpowiedź tylko na jawne
//! `ask` użytkownika), odpowiedź oznaczona jako chatbot
//! głosem systemowym, bez backendu/klucza niedostępny
//! z powodem, token zgody nadawcy na dokładnie tę treść do
//! odbiorcy "chatbot" wymagany, historia sesji czyszczona
//! po wyłączeniu/rozłączeniu, limit 1000 znaków. Bot nie
//! jest znajomym: id "chatbot" jest zarezerwowane w książce
//! adresowej i nie da się do niego zadzwonić.

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::chatbot::{
    ChatMessage, Chatbot, ChatbotBackend, ChatbotConsentToken,
    ChatbotEnvConfig, ChatbotError, ChatbotProvider,
    FakeChatbotBackend, UnavailableChatbotBackend, CHATBOT_ID,
    CHATBOT_LABEL, CHATBOT_VOICE, MAX_CHATBOT_CHARS,
};
use dyskretny_komunikator::commands::{parse_command, Command};
use dyskretny_komunikator::sender_consent::{
    SenderConsentGate, TransmissionKind,
};

/// Backend liczący wywołania: dowód, że bez `ask` (albo bez
/// tokenu zgody) backend nie jest wołany, czyli bot nie
/// pisze pierwszy i nic nie wychodzi bez zgody.
#[derive(Default)]
struct CountingBackend {
    calls: usize,
    last_history_len: usize,
}

impl ChatbotBackend for CountingBackend {
    fn name(&self) -> &str {
        "counting (test)"
    }

    fn reply(
        &mut self,
        history: &[ChatMessage],
        text: &str,
    ) -> Result<String, String> {
        self.calls += 1;
        self.last_history_len = history.len();
        Ok(format!("odpowiedź na: {text}"))
    }
}

fn ask_ok<B: ChatbotBackend>(
    chatbot: &mut Chatbot<B>,
    text: &str,
) -> dyskretny_komunikator::chatbot::ChatbotReply {
    let gate = SenderConsentGate::new();
    chatbot
        .ask(&gate, text, Some(ChatbotConsentToken::grant(text)))
        .unwrap()
}

#[test]
fn chatbot_disabled_by_default_and_not_a_friend() {
    let gate = SenderConsentGate::new();
    let mut chatbot = Chatbot::new(FakeChatbotBackend);
    assert!(!chatbot.is_enabled());
    assert_eq!(chatbot.status().id, CHATBOT_ID);
    assert_eq!(chatbot.status().label, CHATBOT_LABEL);
    assert!(chatbot.history().is_empty());
    // Nawet z tokenem zgody wyłączony bot nie odpowiada.
    let error = chatbot
        .ask(
            &gate,
            "cześć",
            Some(ChatbotConsentToken::grant("cześć")),
        )
        .unwrap_err();
    assert_eq!(error, ChatbotError::Disabled);
    assert!(chatbot.history().is_empty());

    // Bot nie jest człowiekiem ani znajomym: id jest
    // zarezerwowane w książce i nie da się do niego zadzwonić.
    let mut book = AddressBook::new(User::new(
        "armani",
        "Armani",
        Relation::SelfUser,
    ));
    assert!(book
        .add_user(User::new(CHATBOT_ID, "Chatbot", Relation::Friend))
        .is_err());
    assert!(!book.can_connect(CHATBOT_ID));
    assert!(book.require_friend(CHATBOT_ID).is_err());
}

#[test]
fn chatbot_never_writes_first_only_answers_ask() {
    let mut chatbot = Chatbot::new(CountingBackend::default());
    chatbot.enable();
    // Samo włączenie nic nie wysyła i nie ma żadnej
    // odpowiedzi bez ask użytkownika.
    assert!(chatbot.history().is_empty());
    assert_eq!(chatbot.status().history_len, 0);
    assert_eq!(chatbot.backend().calls, 0);

    let reply = ask_ok(&mut chatbot, "jaka pogoda?");
    assert_eq!(reply.from_id, CHATBOT_ID);
    assert_eq!(reply.from_label, CHATBOT_LABEL);
    assert!(reply.is_bot);
    assert_eq!(reply.voice, CHATBOT_VOICE);
    assert_eq!(reply.voice, "system_tts");
    // Odpowiedź oznaczona jako chatbot (bot, nie człowiek),
    // także gdy backend sam jej nie oznaczył.
    assert!(reply.text.starts_with("[Chatbot (bot, nie człowiek)]"));
    assert!(reply.text.contains("jaka pogoda?"));
    assert_eq!(chatbot.history().len(), 2);
}

#[test]
fn fake_backend_reply_is_marked_and_deterministic() {
    let mut chatbot = Chatbot::new(FakeChatbotBackend);
    chatbot.enable();
    let first = ask_ok(&mut chatbot, "hej");
    let second = ask_ok(&mut chatbot, "hej");
    assert_eq!(first.text, second.text);
    assert!(first.text.contains(CHATBOT_LABEL));
    assert!(first.text.contains("fake"));
    assert!(first.is_bot);
}

#[test]
fn ask_without_consent_token_is_blocked() {
    let gate = SenderConsentGate::new();
    let mut chatbot = Chatbot::new(CountingBackend::default());
    chatbot.enable();

    // Bez tokenu: blokada, backend niewołany, historia pusta.
    let error = chatbot.ask(&gate, "sekret", None).unwrap_err();
    assert!(matches!(error, ChatbotError::ConsentBlocked(_)));
    assert!(error.to_string().contains("Nic nie wysłano"));
    assert!(chatbot.history().is_empty());

    // Token na inną treść: blokada.
    let error = chatbot
        .ask(
            &gate,
            "inna treść",
            Some(ChatbotConsentToken::grant("sekret")),
        )
        .unwrap_err();
    assert!(matches!(error, ChatbotError::ConsentBlocked(_)));

    // Token na innego odbiorcę niż "chatbot": blokada.
    let error = chatbot
        .ask(
            &gate,
            "sekret",
            Some(ChatbotConsentToken::grant_for("bakita", "sekret")),
        )
        .unwrap_err();
    assert!(matches!(error, ChatbotError::ConsentBlocked(_)));
    assert!(chatbot.history().is_empty());
    // Żadna zablokowana próba nie wołała backendu.
    assert_eq!(chatbot.backend().calls, 0);

    // Token dokładnie na tę treść do chatbota przechodzi
    // przez bramkę zgody nadawcy jako transmisja jawna,
    // także przy wyłączonych transmisjach automatycznych.
    assert!(TransmissionKind::ExplicitChatbot.is_explicit());
    assert!(gate.allows(TransmissionKind::ExplicitChatbot));
    let reply = ask_ok(&mut chatbot, "sekret");
    assert!(reply.text.contains("sekret"));
    assert_eq!(chatbot.history().len(), 2);
}

#[test]
fn unavailable_without_backend_or_key_gives_reason() {
    let gate = SenderConsentGate::new();
    let mut chatbot = Chatbot::new(UnavailableChatbotBackend::new(
        "brak backendu/klucza",
    ));
    chatbot.enable();
    let status = chatbot.status();
    assert!(!status.available);
    assert!(status.reason.contains("brak backendu/klucza"));
    let error = chatbot
        .ask(
            &gate,
            "cześć",
            Some(ChatbotConsentToken::grant("cześć")),
        )
        .unwrap_err();
    assert_eq!(
        error,
        ChatbotError::Unavailable("brak backendu/klucza".to_string())
    );
    assert!(chatbot.history().is_empty());

    // Konfiguracja bez klucza w env: niedostępny z powodem
    // wskazującym zmienne i Pythona, bez żadnego klucza.
    let config = ChatbotEnvConfig::from_lookup(|_| None);
    assert_eq!(config.provider, None);
    assert!(!config.api_key_present);
    let mut chatbot = Chatbot::from_config(&config);
    chatbot.enable();
    let status = chatbot.status();
    assert!(!status.available);
    assert!(status.reason.contains("DEEPSEEK_API_KEY"));
    assert!(status.reason.contains("chatbot.py"));
}

#[test]
fn env_key_never_in_status_or_debug() {
    let config = ChatbotEnvConfig::from_lookup(|name| match name {
        "DEEPSEEK_API_KEY" => {
            Some("wartosc-testowa-nieprawdziwy-klucz".to_string())
        }
        _ => None,
    });
    assert_eq!(config.provider, Some(ChatbotProvider::DeepSeek));
    assert!(config.api_key_present);
    // Klucz nie jest zapisywany: nie ma go w Debug ani
    // w statusie; powód mówi tylko o braku klienta HTTP
    // w Ruście i prawdziwym API w Pythonie.
    assert!(!format!("{config:?}")
        .contains("wartosc-testowa-nieprawdziwy-klucz"));
    let chatbot = Chatbot::from_config(&config);
    let status = chatbot.status();
    assert!(!status.available);
    assert!(status.reason.contains("DeepSeek"));
    assert!(status.reason.contains("chatbot.py"));
    assert!(!status
        .reason
        .contains("wartosc-testowa-nieprawdziwy-klucz"));
    assert!(!format!("{chatbot:?}")
        .contains("wartosc-testowa-nieprawdziwy-klucz"));

    // Jawny fake backend z env działa i jest oznaczony.
    let config = ChatbotEnvConfig::from_lookup(|name| match name {
        "COMMUNICATOR_CHATBOT_BACKEND" => Some("fake".to_string()),
        _ => None,
    });
    assert!(config.fake_backend);
    let mut chatbot = Chatbot::from_config(&config);
    chatbot.enable();
    assert!(chatbot.status().available);
    let reply = ask_ok(&mut chatbot, "hej");
    assert!(reply.text.contains("fake"));
}

#[test]
fn history_cleared_on_disable_and_disconnect() {
    let mut chatbot = Chatbot::new(FakeChatbotBackend);
    chatbot.enable();
    ask_ok(&mut chatbot, "pierwsze");
    ask_ok(&mut chatbot, "drugie");
    assert_eq!(chatbot.history().len(), 4);

    chatbot.disable();
    assert!(!chatbot.is_enabled());
    assert!(chatbot.history().is_empty());
    // Po ponownym włączeniu nic nie wraca po cichu.
    chatbot.enable();
    assert!(chatbot.history().is_empty());
    ask_ok(&mut chatbot, "trzecie");
    assert_eq!(chatbot.history().len(), 2);

    chatbot.disconnect();
    assert!(!chatbot.is_enabled());
    assert!(chatbot.history().is_empty());
}

#[test]
fn backend_sees_only_bot_session_history() {
    let mut chatbot = Chatbot::new(CountingBackend::default());
    chatbot.enable();
    ask_ok(&mut chatbot, "jedno");
    ask_ok(&mut chatbot, "dwa");
    // Backend widzi tylko historię sesji bota (2 wpisy po
    // pierwszym pytaniu), nic z książki/lokalizacji/innych
    // rozmów — interfejs nie ma do nich dostępu.
    assert_eq!(chatbot.backend().calls, 2);
    assert_eq!(chatbot.backend().last_history_len, 2);
    assert_eq!(chatbot.history().len(), 4);
    assert_eq!(chatbot.history()[0].text, "jedno");
    assert_eq!(chatbot.history()[2].text, "dwa");
}

#[test]
fn too_long_and_empty_text_rejected() {
    let gate = SenderConsentGate::new();
    let mut chatbot = Chatbot::new(FakeChatbotBackend);
    chatbot.enable();

    let too_long = "a".repeat(MAX_CHATBOT_CHARS + 1);
    let error = chatbot
        .ask(
            &gate,
            &too_long,
            Some(ChatbotConsentToken::grant(&too_long)),
        )
        .unwrap_err();
    assert_eq!(
        error,
        ChatbotError::TextTooLong {
            chars: MAX_CHATBOT_CHARS + 1
        }
    );
    assert!(chatbot.history().is_empty());

    // Dokładnie limit przechodzi, pusty tekst nie.
    let at_limit = "a".repeat(MAX_CHATBOT_CHARS);
    assert!(chatbot
        .ask(
            &gate,
            &at_limit,
            Some(ChatbotConsentToken::grant(&at_limit)),
        )
        .is_ok());
    let error = chatbot
        .ask(&gate, "   ", Some(ChatbotConsentToken::grant("   ")))
        .unwrap_err();
    assert_eq!(error, ChatbotError::EmptyText);
}

#[test]
fn chatbot_commands_parse() {
    assert_eq!(
        parse_command("chatbot wlacz"),
        Command::ChatbotControl {
            argument: "wlacz".to_string()
        }
    );
    assert_eq!(
        parse_command("chatbot wyłącz"),
        Command::ChatbotControl {
            argument: "wylacz".to_string()
        }
    );
    assert_eq!(
        parse_command("chatbot status"),
        Command::ChatbotControl {
            argument: "status".to_string()
        }
    );
    assert_eq!(
        parse_command("chatbot"),
        Command::ChatbotControl {
            argument: "status".to_string()
        }
    );
    assert_eq!(
        parse_command("chatbot jaka jest pogoda"),
        Command::ChatbotAsk {
            text: "jaka jest pogoda".to_string()
        }
    );
    assert_eq!(
        parse_command("wiadomosc do chatbota cześć bocie"),
        Command::ChatbotAsk {
            text: "cześć bocie".to_string()
        }
    );
    // Zwykła wiadomość do znajomego bez zmian.
    assert_eq!(
        parse_command("wiadomosc cześć bakita"),
        Command::Text {
            text: "cześć bakita".to_string()
        }
    );
}
