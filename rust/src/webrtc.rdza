//! Interfejs WebRTC rdzenia Rust — uczciwie: BEZ prawdziwego
//! stosu WebRTC.
//!
//! Prawdziwy stos WebRTC (ICE/DTLS/SRTP, kodeki) w Rust bez
//! zależności z crates.io nie istnieje, a ten port używa
//! tylko biblioteki standardowej. Dlatego tu jest interfejs
//! i reguły, jak w pozostałych modułach rdzenia: typy
//! sygnalizacji SDP/ICE, konfiguracja ICE wyłącznie od
//! użytkownika, bramka zgody nadawcy, kanał odbiorcy
//! i fałszywy backend do testów. Prawdziwy backend można
//! wstrzyknąć przez trait [`WebRtcBackend`]
//! (`Session::start_webrtc_with_backend`), gdy pojawi się
//! implementacja; dziś jedyny backend to
//! [`FakeWebRtcBackend`], który niczego nie wysyła do sieci
//! i generuje wyraźnie oznaczone fałszywe SDP.
//!
//! Reguły komunikatora obowiązują WebRTC tak samo jak głos,
//! myśli i RTT:
//! - sygnalizacja tylko do znajomego z książki adresowej
//!   (friend+enabled) i tylko w zaakceptowanym połączeniu
//!   (egzekwuje sesja, `session.rs`); obcy ani nikt przed
//!   akceptacją nie dostaje offer/answer/ICE,
//! - konfiguracja STUN/TURN tylko od użytkownika: domyślna
//!   lista serwerów ICE jest PUSTA, żaden obcy serwer nie
//!   jest wpisany na stałe i nic nie łączy się z siecią
//!   z własnej inicjatywy,
//! - jawne uruchomienie przez użytkownika
//!   (`Session::start_webrtc`) jest zgodą nadawcy na ten
//!   strumień (`TransmissionKind::ExplicitWebRtc`) do
//!   zamknięcia, rozłączenia albo `zgoda wylacz`;
//!   automatyczny WebRTC w tle nie istnieje, a po
//!   `zgoda wylacz` nic nie wznawia się po cichu,
//! - audio z WebRTC dociera kanałem odbiorcy
//!   (słuchawki/V2K, wyciszenie w każdej chwili) tak samo
//!   jak pozostałe ramki głosu sesji.

use std::fmt;

/// Maks. długość SDP w jednej wiadomości sygnalizacji.
pub const WEBRTC_MAX_SDP_CHARS: usize = 65_536;
/// Maks. długość jednego kandydata ICE.
pub const WEBRTC_MAX_ICE_CANDIDATE_CHARS: usize = 1024;

/// Jeden serwer ICE (STUN/TURN) podany przez użytkownika.
///
/// Żaden serwer nie jest domyślny: konfiguracja startuje
/// z pustą listą, a wpisanie serwera to świadoma decyzja
/// właściciela lokalnego systemu. Poświadczenia TURN
/// (`credential`) nie trafiają do `Debug` ani logów.
#[derive(Clone, PartialEq, Eq)]
pub struct IceServer {
    /// Adresy `stun:` / `turn:` / `turns:` podane przez
    /// użytkownika.
    pub urls: Vec<String>,
    pub username: Option<String>,
    pub credential: Option<String>,
}

impl IceServer {
    /// Serwer ICE z adresów użytkownika (bez poświadczeń).
    pub fn new(urls: Vec<String>) -> Result<Self, String> {
        let server = IceServer {
            urls,
            username: None,
            credential: None,
        };
        server.validate()?;
        Ok(server)
    }

    /// Serwer TURN z poświadczeniami użytkownika.
    pub fn with_credentials(
        urls: Vec<String>,
        username: &str,
        credential: &str,
    ) -> Result<Self, String> {
        let server = IceServer {
            urls,
            username: Some(username.to_string()),
            credential: Some(credential.to_string()),
        };
        server.validate()?;
        Ok(server)
    }

    pub fn validate(&self) -> Result<(), String> {
        if self.urls.is_empty() {
            return Err(
                "Serwer ICE bez adresu: podaj co najmniej jeden \
                 adres stun:/turn:/turns:."
                    .to_string(),
            );
        }
        for url in &self.urls {
            validate_ice_url(url)?;
        }
        Ok(())
    }
}

impl fmt::Debug for IceServer {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // Poświadczenie TURN nigdy w Debug/logach.
        f.debug_struct("IceServer")
            .field("urls", &self.urls)
            .field("username", &self.username)
            .field(
                "credential",
                &self.credential.as_ref().map(|_| "***"),
            )
            .finish()
    }
}

fn validate_ice_url(url: &str) -> Result<(), String> {
    let trimmed = url.trim();
    let rest = ["stun:", "turn:", "turns:"]
        .iter()
        .find_map(|scheme| trimmed.strip_prefix(scheme))
        .ok_or_else(|| {
            format!(
                "Nieprawidłowy adres serwera ICE {url:?}: \
                 dozwolone tylko stun:/turn:/turns: podane \
                 przez użytkownika."
            )
        })?;
    if rest.trim().is_empty() || rest.contains(char::is_whitespace) {
        return Err(format!(
            "Nieprawidłowy adres serwera ICE {url:?}: brak hosta."
        ));
    }
    Ok(())
}

/// Konfiguracja WebRTC lokalnego użytkownika.
///
/// Domyślnie lista serwerów ICE jest pusta: żaden obcy
/// STUN/TURN nie jest używany ani wpisany na stałe. Serwery
/// dokłada wyłącznie użytkownik
/// ([`WebRtcConfig::from_user_ice_servers`]).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct WebRtcConfig {
    pub ice_servers: Vec<IceServer>,
}

impl WebRtcConfig {
    /// Konfiguracja domyślna: pusta lista ICE, żaden obcy
    /// serwer.
    pub fn new() -> Self {
        WebRtcConfig::default()
    }

    /// Konfiguracja z serwerami ICE podanymi świadomie przez
    /// użytkownika.
    pub fn from_user_ice_servers(
        ice_servers: Vec<IceServer>,
    ) -> Result<Self, String> {
        let config = WebRtcConfig { ice_servers };
        config.validate()?;
        Ok(config)
    }

    pub fn validate(&self) -> Result<(), String> {
        for server in &self.ice_servers {
            server.validate()?;
        }
        Ok(())
    }
}

/// Wiadomość sygnalizacji WebRTC (SDP/ICE) wymieniana tylko
/// ze znajomym w zaakceptowanym połączeniu, transportem
/// sesji (`ControlMessage::WebRtcSignal`).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WebRtcSignal {
    Offer { sdp: String },
    Answer { sdp: String },
    IceCandidate { candidate: String },
}

impl WebRtcSignal {
    /// Nazwa rodzaju sygnalizacji: `offer`/`answer`/`ice`.
    pub fn kind(&self) -> &'static str {
        match self {
            WebRtcSignal::Offer { .. } => "offer",
            WebRtcSignal::Answer { .. } => "answer",
            WebRtcSignal::IceCandidate { .. } => "ice",
        }
    }

    pub fn validate(&self) -> Result<(), String> {
        match self {
            WebRtcSignal::Offer { sdp }
            | WebRtcSignal::Answer { sdp } => validate_sdp(sdp),
            WebRtcSignal::IceCandidate { candidate } => {
                validate_ice_candidate(candidate)
            }
        }
    }
}

/// SDP musi być niepuste, mieścić się w limicie i zaczynać
/// od linii wersji `v=0` (odrzuca śmieci spoza protokołu).
pub fn validate_sdp(sdp: &str) -> Result<(), String> {
    if sdp.trim().is_empty() {
        return Err("Puste SDP WebRTC.".to_string());
    }
    if sdp.chars().count() > WEBRTC_MAX_SDP_CHARS {
        return Err(format!(
            "SDP WebRTC za długie (maks. {WEBRTC_MAX_SDP_CHARS} \
             znaków)."
        ));
    }
    if !sdp.lines().any(|line| line.trim() == "v=0") {
        return Err(
            "SDP WebRTC bez linii wersji v=0: odrzucone."
                .to_string(),
        );
    }
    Ok(())
}

/// Kandydat ICE musi mieć postać `candidate:...` i mieścić
/// się w limicie.
pub fn validate_ice_candidate(candidate: &str) -> Result<(), String> {
    let trimmed = candidate.trim();
    if trimmed.is_empty()
        || trimmed.chars().count() > WEBRTC_MAX_ICE_CANDIDATE_CHARS
        || !trimmed.starts_with("candidate:")
    {
        return Err(format!(
            "Nieprawidłowy kandydat ICE (wymagane \
             candidate:..., maks. \
             {WEBRTC_MAX_ICE_CANDIDATE_CHARS} znaków)."
        ));
    }
    Ok(())
}

/// Stan peer connection WebRTC w sesji.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum WebRtcState {
    /// Nieuruchomiony (domyślnie); nic nie wychodzi.
    Idle,
    /// Uruchomiony jawną komendą użytkownika, wymiana
    /// offer/answer/ICE w toku.
    Connecting,
    /// Answer wymieniony; strumień aktywny do zamknięcia,
    /// rozłączenia albo `zgoda wylacz`.
    Connected,
    /// Zamknięty; ponowne uruchomienie tylko jawną komendą,
    /// bez cichego wznowienia.
    Closed,
}

impl WebRtcState {
    pub fn label_pl(self) -> &'static str {
        match self {
            WebRtcState::Idle => "wyłączony",
            WebRtcState::Connecting => "łączenie (sygnalizacja)",
            WebRtcState::Connected => "połączony",
            WebRtcState::Closed => "zamknięty",
        }
    }
}

/// Status WebRTC sesji do wyświetlenia (bez SDP, kandydatów
/// i poświadczeń — tylko liczby i flagi).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WebRtcStatus {
    pub state: WebRtcState,
    /// Liczba serwerów ICE z konfiguracji użytkownika
    /// (domyślnie 0 — żaden obcy serwer).
    pub ice_server_count: usize,
    /// Nazwa backendu (`fake` dla fałszywego), `None` przed
    /// uruchomieniem.
    pub backend: Option<&'static str>,
    /// Czy dostępny jest prawdziwy stos WebRTC. W rdzeniu
    /// Rust bez crates.io zawsze `false` — uczciwie.
    pub real_stack_available: bool,
    pub local_sdp_present: bool,
    pub remote_sdp_present: bool,
    pub ice_candidates_received: usize,
}

/// Backend WebRTC: miejsce na prawdziwy stos, gdy będzie
/// dostępny. Rdzeń Rust dostarcza tylko
/// [`FakeWebRtcBackend`]; sesja egzekwuje reguły (znajomy,
/// akceptacja, zgoda nadawcy, kanał odbiorcy) niezależnie
/// od backendu.
pub trait WebRtcBackend {
    fn name(&self) -> &'static str;
    fn create_offer(
        &mut self,
        config: &WebRtcConfig,
    ) -> Result<String, String>;
    fn create_answer(
        &mut self,
        config: &WebRtcConfig,
        offer_sdp: &str,
    ) -> Result<String, String>;
    fn set_remote_answer(
        &mut self,
        answer_sdp: &str,
    ) -> Result<(), String>;
    fn add_ice_candidate(
        &mut self,
        candidate: &str,
    ) -> Result<(), String>;
    fn close(&mut self);
    fn is_closed(&self) -> bool;
}

/// Fałszywy backend WebRTC do testów i demo: generuje
/// wyraźnie oznaczone fałszywe SDP, przyjmuje answer/ICE
/// i niczego nie wysyła do sieci. Serwery ICE z konfiguracji
/// użytkownika są ignorowane (nie ma prawdziwego ICE).
#[derive(Debug, Default)]
pub struct FakeWebRtcBackend {
    closed: bool,
    counter: u64,
    pub remote_answer: Option<String>,
    pub ice_candidates: Vec<String>,
}

impl FakeWebRtcBackend {
    pub fn new() -> Self {
        FakeWebRtcBackend::default()
    }

    fn fake_sdp(&mut self, kind: &str) -> String {
        self.counter += 1;
        format!(
            "v=0\r\n\
             o=- {} 0 IN IP4 127.0.0.1\r\n\
             s=-\r\n\
             a=x-fake-webrtc-backend:{kind}\r\n\
             m=audio 0 UDP/TLS/RTP/SAVPF 111\r\n",
            self.counter
        )
    }

    fn ensure_open(&self) -> Result<(), String> {
        if self.closed {
            Err("Backend WebRTC zamknięty.".to_string())
        } else {
            Ok(())
        }
    }
}

impl WebRtcBackend for FakeWebRtcBackend {
    fn name(&self) -> &'static str {
        "fake"
    }

    fn create_offer(
        &mut self,
        _config: &WebRtcConfig,
    ) -> Result<String, String> {
        self.ensure_open()?;
        Ok(self.fake_sdp("offer"))
    }

    fn create_answer(
        &mut self,
        _config: &WebRtcConfig,
        offer_sdp: &str,
    ) -> Result<String, String> {
        self.ensure_open()?;
        validate_sdp(offer_sdp)?;
        Ok(self.fake_sdp("answer"))
    }

    fn set_remote_answer(
        &mut self,
        answer_sdp: &str,
    ) -> Result<(), String> {
        self.ensure_open()?;
        validate_sdp(answer_sdp)?;
        self.remote_answer = Some(answer_sdp.to_string());
        Ok(())
    }

    fn add_ice_candidate(
        &mut self,
        candidate: &str,
    ) -> Result<(), String> {
        self.ensure_open()?;
        validate_ice_candidate(candidate)?;
        self.ice_candidates.push(candidate.to_string());
        Ok(())
    }

    fn close(&mut self) {
        self.closed = true;
        self.remote_answer = None;
        self.ice_candidates.clear();
    }

    fn is_closed(&self) -> bool {
        self.closed
    }
}

/// Peer connection WebRTC jednej sesji: backend, stan
/// i wymienione SDP/kandydaci. Tworzony wyłącznie jawnym
/// uruchomieniem użytkownika w sesji; zamykany przy
/// rozłączeniu i `zgoda wylacz`, bez cichego wznowienia.
pub struct WebRtcPeer {
    backend: Box<dyn WebRtcBackend>,
    state: WebRtcState,
    local_sdp: Option<String>,
    remote_sdp: Option<String>,
    ice_candidates_received: Vec<String>,
}

impl WebRtcPeer {
    pub fn new(backend: Box<dyn WebRtcBackend>) -> Self {
        WebRtcPeer {
            backend,
            state: WebRtcState::Connecting,
            local_sdp: None,
            remote_sdp: None,
            ice_candidates_received: Vec::new(),
        }
    }

    pub fn state(&self) -> WebRtcState {
        self.state
    }

    pub fn backend_name(&self) -> &'static str {
        self.backend.name()
    }

    pub fn local_sdp_present(&self) -> bool {
        self.local_sdp.is_some()
    }

    pub fn remote_sdp_present(&self) -> bool {
        self.remote_sdp.is_some()
    }

    pub fn ice_candidates_received(&self) -> usize {
        self.ice_candidates_received.len()
    }

    fn ensure_active(&self) -> Result<(), String> {
        if self.state == WebRtcState::Closed
            || self.backend.is_closed()
        {
            Err(
                "WebRTC zamknięty: uruchom ponownie jawną \
                 komendą użytkownika."
                    .to_string(),
            )
        } else {
            Ok(())
        }
    }

    /// Lokalne SDP offer z backendu (do wysłania znajomemu
    /// transportem sesji przez warstwę sesji).
    pub fn create_offer(
        &mut self,
        config: &WebRtcConfig,
    ) -> Result<String, String> {
        self.ensure_active()?;
        let sdp = self.backend.create_offer(config)?;
        validate_sdp(&sdp)?;
        self.local_sdp = Some(sdp.clone());
        self.state = WebRtcState::Connecting;
        Ok(sdp)
    }

    /// Przyjęcie offer znajomego i wygenerowanie answer;
    /// po wymianie answer strumień jest aktywny.
    pub fn accept_offer(
        &mut self,
        config: &WebRtcConfig,
        offer_sdp: &str,
    ) -> Result<String, String> {
        self.ensure_active()?;
        validate_sdp(offer_sdp)?;
        let answer = self.backend.create_answer(config, offer_sdp)?;
        validate_sdp(&answer)?;
        self.remote_sdp = Some(offer_sdp.to_string());
        self.local_sdp = Some(answer.clone());
        self.state = WebRtcState::Connected;
        Ok(answer)
    }

    /// Przyjęcie answer znajomego na nasz offer.
    pub fn accept_answer(
        &mut self,
        answer_sdp: &str,
    ) -> Result<(), String> {
        self.ensure_active()?;
        validate_sdp(answer_sdp)?;
        self.backend.set_remote_answer(answer_sdp)?;
        self.remote_sdp = Some(answer_sdp.to_string());
        self.state = WebRtcState::Connected;
        Ok(())
    }

    /// Przyjęcie kandydata ICE znajomego.
    pub fn add_ice_candidate(
        &mut self,
        candidate: &str,
    ) -> Result<(), String> {
        self.ensure_active()?;
        validate_ice_candidate(candidate)?;
        self.backend.add_ice_candidate(candidate)?;
        self.ice_candidates_received
            .push(candidate.to_string());
        Ok(())
    }

    /// Zamknięcie: backend zamykany, SDP i kandydaci
    /// czyszczone. Ponowne uruchomienie tylko jawną komendą
    /// użytkownika (nowy peer), bez cichego wznowienia.
    pub fn close(&mut self) {
        self.backend.close();
        self.state = WebRtcState::Closed;
        self.local_sdp = None;
        self.remote_sdp = None;
        self.ice_candidates_received.clear();
    }
}
