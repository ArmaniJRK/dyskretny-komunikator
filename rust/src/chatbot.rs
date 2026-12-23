//! Chatbot (np. DeepSeek) jako wyraźnie oznaczony bot —
//! interfejs w rdzeniu Rust, bez prawdziwego HTTP.
//!
//! Zasady (te same co w Pythonie, `chatbot.py`):
//! - Chatbot to bot, nie człowiek i nie znajomy: stałe id
//!   [`CHATBOT_ID`] (`"chatbot"`, zarezerwowane w książce
//!   adresowej — nie da się dodać go jako kontaktu ani do
//!   niego zadzwonić) i etykieta [`CHATBOT_LABEL`]. Każda
//!   odpowiedź jest oznaczona jako chatbot i wypowiadana
//!   głosem systemowym ([`CHATBOT_VOICE`] = `system_tts`),
//!   nigdy sklonowanym głosem użytkownika.
//! - Domyślnie WYŁĄCZONY. Włącza go tylko lokalny właściciel
//!   (`chatbot wlacz`); samo włączenie nic nie wysyła.
//! - Rozmowa tylko z inicjatywy użytkownika: jedyna droga do
//!   odpowiedzi to [`Chatbot::ask`]. Nie ma API, którym bot
//!   mógłby napisać albo zadzwonić pierwszy (brak
//!   initiate/poll/inbox) — bez `ask` nie ma odpowiedzi.
//! - Bot nie ma dostępu do książki adresowej, lokalizacji
//!   ani innych rozmów: backend dostaje wyłącznie tekst
//!   bieżącego pytania i historię sesji tego bota
//!   ([`ChatbotBackend::reply`]).
//! - Zgoda nadawcy: `ask` wymaga jawnego tokenu zgody
//!   ([`ChatbotConsentToken`]) na dokładnie tę treść do
//!   odbiorcy `"chatbot"` i przechodzi przez istniejącą
//!   bramkę [`SenderConsentGate`] jako transmisja jawna
//!   (`TransmissionKind::ExplicitChatbot`). Bez tokenu albo
//!   z tokenem na inną treść/odbiorcę nic nie wychodzi.
//!   W CLI token tworzy jawna komenda użytkownika
//!   (`chatbot <tekst>` / `wiadomosc do chatbota <tekst>`),
//!   tak jak jawna komenda jest zgodą na jedną transmisję
//!   w bramce zgody nadawcy.
//! - Historia żyje tylko w sesji bota w pamięci, jest
//!   czyszczona przy wyłączeniu/rozłączeniu i ma limit
//!   długości pytania 1000 znaków, jak wiadomości tekstowe.
//!
//! Backend: trait [`ChatbotBackend`] + deterministyczny
//! fałszywy backend do testów ([`FakeChatbotBackend`]).
//! Prawdziwe API DeepSeek/OpenAI wymaga HTTPS (TLS), którego
//! biblioteka standardowa Rusta nie ma, a zero zależności
//! z crates.io to zasada tego portu — dlatego w Ruście nie
//! ma klienta HTTP chatbota. Prawdziwe API
//! DeepSeek/OpenAI/Ollama jest w Pythonie (`chatbot.py`);
//! tu jest interfejs, reguły i status dostępności.
//! Konfiguracja z env (`DEEPSEEK_API_KEY`, `OPENAI_API_KEY`,
//! `OLLAMA_HOST`) jest odczytywana wyłącznie do statusu
//! dostępności: zapisywana jest tylko flaga obecności
//! klucza, nigdy sam klucz — nie trafia on do statusu,
//! logów ani `Debug`. Jawny backend testowy w CLI włącza
//! `COMMUNICATOR_CHATBOT_BACKEND=fake` (odpowiedzi oznaczone
//! jako fake, to nie jest prawdziwy model).

use std::fmt;

use crate::sender_consent::{SenderConsentGate, TransmissionKind};

/// Stałe id chatbota. Zarezerwowane w książce adresowej:
/// bot nie jest kontaktem ani znajomym.
pub const CHATBOT_ID: &str = "chatbot";

/// Etykieta pokazywana przy każdej odpowiedzi bota.
pub const CHATBOT_LABEL: &str = "Chatbot (bot, nie człowiek)";

/// Głos odpowiedzi bota: systemowy TTS, nigdy sklonowany
/// głos użytkownika.
pub const CHATBOT_VOICE: &str = "system_tts";

/// Limit długości pytania, jak wiadomości tekstowych
/// (`session::MAX_TEXT_MESSAGE_CHARS`).
pub const MAX_CHATBOT_CHARS: usize = 1000;

/// Limit historii sesji bota (wiadomości użytkownika i bota
/// razem); starsze wypadają, historia i tak znika przy
/// wyłączeniu.
pub const MAX_CHATBOT_HISTORY: usize = 50;

/// Zmienna env jawnego backendu testowego (fake) w CLI.
pub const ENV_FAKE_BACKEND: &str = "COMMUNICATOR_CHATBOT_BACKEND";

/// Rola wpisu w historii sesji bota.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatRole {
    User,
    Chatbot,
}

/// Jeden wpis historii sesji bota — tylko to (plus bieżące
/// pytanie) widzi backend. Żadnej książki adresowej,
/// lokalizacji ani innych rozmów.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatMessage {
    pub role: ChatRole,
    pub text: String,
}

/// Odpowiedź chatbota, zawsze oznaczona jako bot.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatbotReply {
    /// Zawsze [`CHATBOT_ID`].
    pub from_id: &'static str,
    /// Zawsze [`CHATBOT_LABEL`].
    pub from_label: &'static str,
    /// Zawsze `true`: to bot, nie człowiek.
    pub is_bot: bool,
    /// Tekst z prefiksem `[Chatbot (bot, nie człowiek)]`.
    pub text: String,
    /// Zawsze [`CHATBOT_VOICE`] (`system_tts`).
    pub voice: &'static str,
}

/// Błąd `ask`: nic nie zostało wysłane do backendu, chyba
/// że błąd pochodzi z samego backendu.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ChatbotError {
    /// Chatbot wyłączony (domyślnie); włącza lokalny
    /// właściciel komendą `chatbot wlacz`.
    Disabled,
    /// Puste pytanie.
    EmptyText,
    /// Pytanie dłuższe niż [`MAX_CHATBOT_CHARS`] znaków.
    TextTooLong { chars: usize },
    /// Brak tokenu zgody albo token na inną treść/odbiorcę:
    /// bramka zgody nadawcy blokuje, nic nie wysłano.
    ConsentBlocked(String),
    /// Backend niedostępny (brak backendu/klucza albo brak
    /// klienta HTTP w Ruście) — powód bez klucza.
    Unavailable(String),
    /// Backend zwrócił błąd.
    Backend(String),
}

impl fmt::Display for ChatbotError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ChatbotError::Disabled => write!(
                f,
                "{CHATBOT_LABEL} jest wyłączony (domyślnie). \
                 Włącz świadomie komendą chatbot wlacz."
            ),
            ChatbotError::EmptyText => {
                write!(f, "Pytanie do chatbota jest puste.")
            }
            ChatbotError::TextTooLong { chars } => write!(
                f,
                "Pytanie do chatbota za długie ({chars} znaków, \
                 maks. {MAX_CHATBOT_CHARS})."
            ),
            ChatbotError::ConsentBlocked(reason) => write!(
                f,
                "Brak zgody nadawcy na wysyłkę do chatbota: \
                 {reason}. Nic nie wysłano."
            ),
            ChatbotError::Unavailable(reason) => {
                write!(f, "{CHATBOT_LABEL} niedostępny: {reason}")
            }
            ChatbotError::Backend(reason) => {
                write!(f, "Błąd backendu chatbota: {reason}")
            }
        }
    }
}

impl std::error::Error for ChatbotError {}

/// Jednorazowy token zgody nadawcy na dokładnie jedną
/// treść do odbiorcy `"chatbot"`.
///
/// Token tworzy jawna komenda użytkownika (w CLI:
/// `chatbot <tekst>` / `wiadomosc do chatbota <tekst>`).
/// Jest zużywany przez [`Chatbot::ask`] (przekazywany przez
/// wartość), więc nie da się go użyć drugi raz ani na inną
/// treść. `Debug` nie pokazuje treści pytania.
pub struct ChatbotConsentToken {
    recipient: String,
    text: String,
}

impl ChatbotConsentToken {
    /// Zgoda na wysyłkę dokładnie `text` do chatbota.
    pub fn grant(text: &str) -> Self {
        ChatbotConsentToken {
            recipient: CHATBOT_ID.to_string(),
            text: text.trim().to_string(),
        }
    }

    /// Zgoda na wysyłkę `text` do wskazanego odbiorcy;
    /// `ask` przyjmie tylko odbiorcę `"chatbot"`.
    pub fn grant_for(recipient: &str, text: &str) -> Self {
        ChatbotConsentToken {
            recipient: recipient.trim().to_lowercase(),
            text: text.trim().to_string(),
        }
    }

    pub fn recipient(&self) -> &str {
        &self.recipient
    }

    fn matches(&self, text: &str) -> Result<(), ChatbotError> {
        if self.recipient != CHATBOT_ID {
            return Err(ChatbotError::ConsentBlocked(format!(
                "token zgody jest na odbiorcę {:?}, nie na \
                 {CHATBOT_ID:?}",
                self.recipient
            )));
        }
        if self.text != text {
            return Err(ChatbotError::ConsentBlocked(
                "token zgody jest na inną treść niż pytanie"
                    .to_string(),
            ));
        }
        Ok(())
    }
}

impl fmt::Debug for ChatbotConsentToken {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // Treść pytania użytkownika nie trafia do logów/Debug.
        f.debug_struct("ChatbotConsentToken")
            .field("recipient", &self.recipient)
            .field("text_chars", &self.text.chars().count())
            .finish()
    }
}

/// Backend chatbota. Dostaje wyłącznie historię sesji tego
/// bota i bieżące pytanie — bez książki adresowej,
/// lokalizacji i innych rozmów. Nie ma metody inicjowania
/// rozmowy: backend odpowiada tylko na `ask` użytkownika.
pub trait ChatbotBackend {
    /// Nazwa backendu do statusu (bez kluczy).
    fn name(&self) -> &str;

    /// Czy backend może odpowiedzieć; `Err(powód)` znaczy
    /// niedostępny (powód bez klucza).
    fn available(&self) -> Result<(), String> {
        Ok(())
    }

    /// Odpowiedź na pytanie użytkownika przy historii sesji
    /// bota. Zwrócony tekst i tak zostanie oznaczony jako
    /// chatbot przez [`Chatbot::ask`].
    fn reply(
        &mut self,
        history: &[ChatMessage],
        text: &str,
    ) -> Result<String, String>;
}

impl ChatbotBackend for Box<dyn ChatbotBackend> {
    fn name(&self) -> &str {
        (**self).name()
    }

    fn available(&self) -> Result<(), String> {
        (**self).available()
    }

    fn reply(
        &mut self,
        history: &[ChatMessage],
        text: &str,
    ) -> Result<String, String> {
        (**self).reply(history, text)
    }
}

/// Deterministyczny fałszywy backend do testów (i jawnego
/// trybu demo `COMMUNICATOR_CHATBOT_BACKEND=fake`).
/// Odpowiedź jest oznaczona jako chatbot i mówi wprost, że
/// to fake — nie udaje prawdziwego modelu ani człowieka.
#[derive(Debug, Default)]
pub struct FakeChatbotBackend;

impl ChatbotBackend for FakeChatbotBackend {
    fn name(&self) -> &str {
        "fake (backend testowy, nie prawdziwy model)"
    }

    fn reply(
        &mut self,
        _history: &[ChatMessage],
        text: &str,
    ) -> Result<String, String> {
        Ok(format!(
            "[{CHATBOT_LABEL}] Odpowiedź testowa fake \
             backendu na pytanie: {text}"
        ))
    }
}

/// Backend niedostępny: brak backendu/klucza albo brak
/// klienta HTTP w Ruście (prawdziwe API jest w Pythonie).
/// Powód nigdy nie zawiera klucza.
#[derive(Debug, Clone)]
pub struct UnavailableChatbotBackend {
    reason: String,
}

impl UnavailableChatbotBackend {
    pub fn new(reason: impl Into<String>) -> Self {
        UnavailableChatbotBackend {
            reason: reason.into(),
        }
    }
}

impl ChatbotBackend for UnavailableChatbotBackend {
    fn name(&self) -> &str {
        "brak (niedostępny)"
    }

    fn available(&self) -> Result<(), String> {
        Err(self.reason.clone())
    }

    fn reply(
        &mut self,
        _history: &[ChatMessage],
        _text: &str,
    ) -> Result<String, String> {
        Err(self.reason.clone())
    }
}

/// Dostawca prawdziwego API rozpoznany z env (tylko do
/// statusu; sam klient HTTP jest w Pythonie).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatbotProvider {
    DeepSeek,
    OpenAi,
    Ollama,
}

impl ChatbotProvider {
    pub fn label(&self) -> &'static str {
        match self {
            ChatbotProvider::DeepSeek => "DeepSeek",
            ChatbotProvider::OpenAi => "OpenAI",
            ChatbotProvider::Ollama => "Ollama",
        }
    }
}

/// Konfiguracja chatbota z env — wyłącznie do statusu
/// dostępności. Klucz API nie jest zapisywany, tylko flaga
/// jego obecności, więc nie może wyciec do statusu, logów
/// ani `Debug`.
#[derive(Clone, PartialEq, Eq)]
pub struct ChatbotEnvConfig {
    pub provider: Option<ChatbotProvider>,
    pub api_key_present: bool,
    pub fake_backend: bool,
}

impl fmt::Debug for ChatbotEnvConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ChatbotEnvConfig")
            .field("provider", &self.provider)
            .field("api_key_present", &self.api_key_present)
            .field("fake_backend", &self.fake_backend)
            .finish()
    }
}

impl ChatbotEnvConfig {
    /// Odczyt z podanego źródła zmiennych (testowalny bez
    /// ruszania prawdziwego env). Wartości kluczy są tylko
    /// sprawdzane pod kątem niepustości i odrzucane.
    pub fn from_lookup(
        lookup: impl Fn(&str) -> Option<String>,
    ) -> Self {
        let present = |name: &str| {
            lookup(name)
                .map(|value| !value.trim().is_empty())
                .unwrap_or(false)
        };
        let fake_backend = lookup(ENV_FAKE_BACKEND)
            .map(|value| value.trim().eq_ignore_ascii_case("fake"))
            .unwrap_or(false);
        let (provider, api_key_present) =
            if present("DEEPSEEK_API_KEY") {
                (Some(ChatbotProvider::DeepSeek), true)
            } else if present("OPENAI_API_KEY") {
                (Some(ChatbotProvider::OpenAi), true)
            } else if present("OLLAMA_HOST")
                || present("OLLAMA_BASE_URL")
            {
                // Ollama lokalnie zwykle bez klucza API.
                (Some(ChatbotProvider::Ollama), false)
            } else {
                (None, false)
            };
        ChatbotEnvConfig {
            provider,
            api_key_present,
            fake_backend,
        }
    }

    /// Odczyt z prawdziwego środowiska procesu.
    pub fn from_env() -> Self {
        ChatbotEnvConfig::from_lookup(|name| std::env::var(name).ok())
    }

    /// Backend wynikający z konfiguracji: jawny fake albo
    /// niedostępny z powodem (bez klucza). Prawdziwy klient
    /// HTTP DeepSeek/OpenAI/Ollama jest w Pythonie
    /// (`chatbot.py`) — std Rusta nie ma TLS, a port nie
    /// używa zależności z crates.io.
    pub fn backend(&self) -> Box<dyn ChatbotBackend> {
        if self.fake_backend {
            return Box::new(FakeChatbotBackend);
        }
        let reason = match self.provider {
            Some(provider) => format!(
                "skonfigurowano {} (klucz {}), ale Rust nie ma \
                 klienta HTTP/TLS chatbota (tylko std, zero \
                 zależności) — prawdziwe API jest w Pythonie \
                 (chatbot.py)",
                provider.label(),
                if self.api_key_present {
                    "obecny w env"
                } else {
                    "nie jest wymagany"
                }
            ),
            None => "brak backendu/klucza: ustaw \
                     DEEPSEEK_API_KEY albo OPENAI_API_KEY \
                     (prawdziwe API działa w Pythonie, \
                     chatbot.py) albo jawny backend testowy \
                     COMMUNICATOR_CHATBOT_BACKEND=fake"
                .to_string(),
        };
        Box::new(UnavailableChatbotBackend::new(reason))
    }
}

/// Stan chatbota do `chatbot status` (bez kluczy i treści).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatbotStatus {
    pub id: &'static str,
    pub label: &'static str,
    pub enabled: bool,
    pub available: bool,
    pub backend_name: String,
    pub reason: String,
    pub history_len: usize,
}

impl fmt::Display for ChatbotStatus {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "{} (id: {}): {}, backend: {}, historia sesji: {} \
             wiadomości. {}",
            self.label,
            self.id,
            if self.enabled {
                "WŁĄCZONY"
            } else {
                "WYŁĄCZONY (domyślnie)"
            },
            self.backend_name,
            self.history_len,
            self.reason
        )
    }
}

/// Chatbot w lokalnym systemie właściciela. Domyślnie
/// wyłączony; włącza tylko lokalny właściciel. Jedyna
/// droga do odpowiedzi to [`Chatbot::ask`] z tokenem zgody
/// — bot nigdy nie pisze ani nie dzwoni pierwszy.
pub struct Chatbot<B: ChatbotBackend> {
    enabled: bool,
    backend: B,
    history: Vec<ChatMessage>,
}

impl<B: ChatbotBackend> Chatbot<B> {
    /// Chatbot wyłączony (stan domyślny), pusta historia.
    pub fn new(backend: B) -> Self {
        Chatbot {
            enabled: false,
            backend,
            history: Vec::new(),
        }
    }

    pub fn is_enabled(&self) -> bool {
        self.enabled
    }

    /// Historia tylko sesji tego bota (w pamięci).
    pub fn history(&self) -> &[ChatMessage] {
        &self.history
    }

    pub fn backend_name(&self) -> &str {
        self.backend.name()
    }

    /// Backend (np. do testów liczących wywołania).
    pub fn backend(&self) -> &B {
        &self.backend
    }

    /// Świadome włączenie przez lokalnego właściciela
    /// (`chatbot wlacz`). Samo włączenie nic nie wysyła
    /// i bot nie pisze pierwszy.
    pub fn enable(&mut self) {
        self.enabled = true;
    }

    /// Wyłączenie (`chatbot wylacz`): czyści historię
    /// sesji, bez cichego wznowienia po ponownym włączeniu.
    pub fn disable(&mut self) {
        self.enabled = false;
        self.history.clear();
    }

    /// Rozłączenie z chatbotem: jak wyłączenie, historia
    /// sesji czyszczona.
    pub fn disconnect(&mut self) {
        self.disable();
    }

    pub fn status(&self) -> ChatbotStatus {
        let (available, reason) = match self.backend.available() {
            Ok(()) => (
                true,
                "backend dostępny; bot odpowiada tylko na \
                 Twoje pytanie (chatbot <tekst>), nigdy nie \
                 pisze pierwszy."
                    .to_string(),
            ),
            Err(reason) => (false, reason),
        };
        ChatbotStatus {
            id: CHATBOT_ID,
            label: CHATBOT_LABEL,
            enabled: self.enabled,
            available,
            backend_name: self.backend.name().to_string(),
            reason,
            history_len: self.history.len(),
        }
    }

    /// Pytanie użytkownika do chatbota — jedyna inicjatywa
    /// w tej rozmowie.
    ///
    /// Wymaga: włączonego chatbota, jawnego tokenu zgody na
    /// dokładnie tę treść do odbiorcy `"chatbot"` i przejścia
    /// istniejącej bramki zgody nadawcy (transmisja jawna).
    /// Bez tokenu nic nie wychodzi do backendu. Backend
    /// dostaje tylko historię sesji bota i to pytanie.
    /// Odpowiedź jest oznaczona jako chatbot, głosem
    /// systemowym.
    pub fn ask(
        &mut self,
        gate: &SenderConsentGate,
        text: &str,
        token: Option<ChatbotConsentToken>,
    ) -> Result<ChatbotReply, ChatbotError> {
        if !self.enabled {
            return Err(ChatbotError::Disabled);
        }
        let cleaned = text.trim();
        if cleaned.is_empty() {
            return Err(ChatbotError::EmptyText);
        }
        let chars = cleaned.chars().count();
        if chars > MAX_CHATBOT_CHARS {
            return Err(ChatbotError::TextTooLong { chars });
        }
        let token = token.ok_or_else(|| {
            ChatbotError::ConsentBlocked(
                "brak jawnego tokenu zgody na tę treść do \
                 odbiorcy \"chatbot\""
                    .to_string(),
            )
        })?;
        token.matches(cleaned)?;
        gate.authorize(TransmissionKind::ExplicitChatbot)
            .map_err(|error| {
                ChatbotError::ConsentBlocked(error.to_string())
            })?;
        if let Err(reason) = self.backend.available() {
            return Err(ChatbotError::Unavailable(reason));
        }
        let raw = self
            .backend
            .reply(&self.history, cleaned)
            .map_err(ChatbotError::Backend)?;
        let prefix = format!("[{CHATBOT_LABEL}]");
        let marked = if raw.trim_start().starts_with(&prefix) {
            raw
        } else {
            format!("{prefix} {raw}")
        };
        self.history.push(ChatMessage {
            role: ChatRole::User,
            text: cleaned.to_string(),
        });
        self.history.push(ChatMessage {
            role: ChatRole::Chatbot,
            text: marked.clone(),
        });
        if self.history.len() > MAX_CHATBOT_HISTORY {
            let excess = self.history.len() - MAX_CHATBOT_HISTORY;
            self.history.drain(..excess);
        }
        Ok(ChatbotReply {
            from_id: CHATBOT_ID,
            from_label: CHATBOT_LABEL,
            is_bot: true,
            text: marked,
            voice: CHATBOT_VOICE,
        })
    }
}

impl Chatbot<Box<dyn ChatbotBackend>> {
    /// Chatbot z konfiguracji env (wyłączony domyślnie):
    /// jawny fake, albo niedostępny z powodem — prawdziwe
    /// API DeepSeek/OpenAI/Ollama jest w Pythonie.
    pub fn from_env() -> Self {
        Chatbot::new(ChatbotEnvConfig::from_env().backend())
    }

    /// Chatbot z podanej konfiguracji (testy, CLI).
    pub fn from_config(config: &ChatbotEnvConfig) -> Self {
        Chatbot::new(config.backend())
    }
}

impl<B: ChatbotBackend> fmt::Debug for Chatbot<B> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // Bez treści historii i bez kluczy (backend ich nie
        // trzyma; nazwa backendu jest bezpieczna).
        f.debug_struct("Chatbot")
            .field("id", &CHATBOT_ID)
            .field("label", &CHATBOT_LABEL)
            .field("enabled", &self.enabled)
            .field("backend", &self.backend.name())
            .field("history_len", &self.history.len())
            .finish()
    }
}
