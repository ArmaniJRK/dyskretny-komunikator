//! Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe,
//! przepływ myśli i kanał głosu odbiorcy. Odpowiednik rdzenia
//! klasy Communicator z communicator.py (bez sieci i audio
//! sprzętowego — transport i syntezator są interfejsami).
//!
//! Bramka zgody nadawcy (`sender_consent.rs`): każda
//! transmisja wychodząca z sesji idzie przez
//! `send_control_gated` / `send_audio_frame_gated`. Jawna
//! komenda lokalnego właściciela (`zadzwon`, `mysl`,
//! `wiadomosc`, `odbierz`, `odrzuc`, `rozlacz`) jest zgodą
//! na tę jedną transmisję i przechodzi zawsze. Transmisje
//! automatyczne / w tle (automatyczna odpowiedź kontrolna,
//! opróżnianie kolejki myśli przez mechanizm w tle, ponowna
//! wysyłka) są domyślnie wyłączone i wymagają świadomego
//! włączenia komendą `zgoda wlacz`; `zgoda wylacz` wyłącza
//! je i czyści kolejkę myśli oraz zapamiętaną ponowną
//! wysyłkę, bez cichego wznowienia po ponownym włączeniu.
//!
//! Właściciel/root jest zawsze lokalny: każdy użytkownik
//! u siebie jest „Armanim” swojego systemu, nie ma
//! globalnego administratora i nikt z zewnątrz nie ma
//! ROOT_PERMISSION w cudzym systemie. Bramkę zmienia tylko
//! lokalny właściciel tej sesji.
//!
//! RTT (tekst na żywo, `rtt.rs`) i WebRTC (interfejs bez
//! prawdziwego stosu, `webrtc.rs`) obowiązują te same
//! reguły: tylko znajomy (friend+enabled), nic przed
//! akceptacją połączenia, domyślnie wyłączone; jawne
//! włączenie (`rtt wlacz`, uruchomienie WebRTC) jest zgodą
//! nadawcy na ten strumień do wyłączenia/zamknięcia,
//! rozłączenia albo `zgoda wylacz`, bez cichego wznowienia.
//! Historia RTT żyje tylko w sesji i znika przy
//! rozłączeniu, odrzuceniu, timeoutcie i `zgoda wylacz`.

use crate::address_book::{AddressBook, BookError};
use crate::call::{CallManager, CallState, InviteAction};
use crate::rtt::{RttChannel, RttFrame, RttSnapshot, RttStatus};
use crate::sender_consent::{SenderConsentGate, TransmissionKind};
use crate::telemetry::Telemetry;
use crate::thought::{validate_thought_text, ThoughtDelivery, ThoughtQueue};
use crate::transport::{ControlMessage, Transport};
use crate::voice::{SenderVoiceProfile, VoiceSynthesizer};
use crate::voice_delivery::VoiceDeliveryRouter;
use crate::webrtc::{
    validate_ice_candidate, FakeWebRtcBackend, WebRtcBackend,
    WebRtcConfig, WebRtcPeer, WebRtcSignal, WebRtcState,
    WebRtcStatus,
};

pub const MAX_TEXT_MESSAGE_CHARS: usize = 1000;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ChatMessage {
    pub from: String,
    pub to: String,
    pub text: String,
    pub direction: &'static str, // out / in
}

pub struct Session<T: Transport, S: VoiceSynthesizer> {
    pub book: AddressBook,
    pub peer_id: String,
    pub call: CallManager,
    pub transport: T,
    pub synthesizer: S,
    pub voice_profile: Option<SenderVoiceProfile>,
    pub voice_router: VoiceDeliveryRouter,
    pub thoughts: ThoughtQueue,
    pub messages: Vec<ChatMessage>,
    /// Telemetria sesji (domyślnie wyłączona); zdarzenie
    /// `rtt.frame` niesie tylko kierunek i przedział
    /// długości, bez treści tekstu na żywo.
    pub telemetry: Telemetry,
    /// Kanał RTT sesji; domyślnie wyłączony u obu stron.
    rtt: RttChannel,
    /// Konfiguracja ICE WebRTC wyłącznie od użytkownika;
    /// domyślnie pusta lista, żaden obcy serwer.
    webrtc_config: WebRtcConfig,
    /// Peer WebRTC po jawnym uruchomieniu przez użytkownika;
    /// `None` przed uruchomieniem.
    webrtc: Option<WebRtcPeer>,
    /// Bramka zgody nadawcy lokalnego właściciela; zmienia
    /// ją tylko on, metodami sesji (`zgoda wlacz/wylacz`).
    sender_consent: SenderConsentGate,
    /// Ostatnia wiadomość tekstowa do ewentualnej ponownej
    /// wysyłki automatycznej; `zgoda wylacz` ją kasuje.
    last_text_message: Option<String>,
    now: f64,
}

impl<T: Transport, S: VoiceSynthesizer> Session<T, S> {
    /// Sesja tylko dla friend+enabled; obcy jest odrzucany od razu.
    /// Transmisje automatyczne startują wyłączone (bramka
    /// zgody nadawcy), jawne komendy działają od razu.
    pub fn new(
        book: AddressBook,
        peer_id: &str,
        transport: T,
        synthesizer: S,
        voice_router: VoiceDeliveryRouter,
    ) -> Result<Self, BookError> {
        let peer = book.require_friend(peer_id)?.id.clone();
        Ok(Session {
            book,
            call: CallManager::new(&peer),
            peer_id: peer,
            transport,
            synthesizer,
            voice_profile: None,
            voice_router,
            thoughts: ThoughtQueue::default(),
            messages: Vec::new(),
            telemetry: Telemetry::disabled(),
            rtt: RttChannel::new(),
            webrtc_config: WebRtcConfig::new(),
            webrtc: None,
            sender_consent: SenderConsentGate::new(),
            last_text_message: None,
            now: 0.0,
        })
    }

    /// Zegar monotoniczny sesji (sekundy); testy ustawiają ręcznie.
    pub fn set_now(&mut self, now: f64) {
        self.now = now;
    }

    pub fn audio_allowed(&self) -> bool {
        self.call.audio_allowed()
    }

    /// Bramka zgody nadawcy lokalnego właściciela (tylko
    /// odczyt; stan zmieniają metody sesji poniżej).
    pub fn sender_consent(&self) -> &SenderConsentGate {
        &self.sender_consent
    }

    /// Czy transmisje automatyczne / w tle są świadomie
    /// włączone przez lokalnego właściciela (`zgoda wlacz`).
    /// Domyślnie `false`.
    pub fn automatic_transmissions_enabled(&self) -> bool {
        self.sender_consent.automatic_enabled()
    }

    /// `zgoda wlacz`: lokalny właściciel świadomie włącza
    /// transmisje automatyczne / w tle. Samo włączenie nic
    /// nie wysyła i niczego nie wznawia po cichu — kolejka
    /// myśli wyczyszczona przy wyłączeniu nie wraca.
    pub fn enable_automatic_transmissions(&mut self) {
        self.sender_consent.enable_automatic();
    }

    /// `zgoda wylacz`: wyłącza transmisje automatyczne /
    /// w tle, czyści kolejkę myśli i zapamiętaną wiadomość
    /// do ponownej wysyłki. Zwraca wyczyszczone myśli.
    /// Działa także, gdy automatyka była już wyłączona
    /// (cofnięcie zgody na myśli czekające w kolejce), więc
    /// po ponownym `zgoda wlacz` nic nie wraca po cichu.
    pub fn disable_automatic_transmissions(
        &mut self,
    ) -> Vec<ThoughtDelivery> {
        // `zgoda wylacz` kończy też strumienie RTT i WebRTC:
        // rozmówca dostaje rtt_state off, historia RTT znika,
        // peer WebRTC jest zamykany; bez cichego wznowienia
        // po ponownym `zgoda wlacz`.
        if (self.rtt.local_enabled() || self.rtt.peer_enabled())
            && self.audio_allowed()
        {
            if let Some(call_id) = self.call.call_id.clone() {
                let _ = self.send_control_gated(
                    TransmissionKind::ExplicitRtt,
                    ControlMessage::RttState {
                        call_id,
                        enabled: false,
                    },
                );
            }
        }
        self.reset_realtime();
        self.sender_consent.disable_automatic();
        self.last_text_message = None;
        self.thoughts.clear(
            "zgoda na transmisje automatyczne wyłączona \
             (zgoda wylacz)",
        )
    }

    /// Ustawienie zgody na transmisje automatyczne przez
    /// lokalnego właściciela; wyłączenie czyści kolejkę
    /// myśli jak `zgoda wylacz` i zwraca wyczyszczone myśli.
    pub fn set_automatic_transmissions(
        &mut self,
        enabled: bool,
    ) -> Vec<ThoughtDelivery> {
        if enabled {
            self.enable_automatic_transmissions();
            Vec::new()
        } else {
            self.disable_automatic_transmissions()
        }
    }

    /// Bramka przed wysyłką pakietu kontrolnego: bez zgody
    /// nadawcy nic nie idzie do transportu.
    fn send_control_gated(
        &mut self,
        kind: TransmissionKind,
        message: ControlMessage,
    ) -> Result<(), String> {
        self.sender_consent
            .authorize(kind)
            .map_err(|error| error.to_string())?;
        self.transport.send_control(message);
        Ok(())
    }

    /// Bramka przed wysyłką ramki audio: bez zgody nadawcy
    /// nic nie idzie do transportu.
    fn send_audio_frame_gated(
        &mut self,
        kind: TransmissionKind,
        pcm: &[u8],
    ) -> Result<(), String> {
        self.sender_consent
            .authorize(kind)
            .map_err(|error| error.to_string())?;
        self.transport.send_audio_frame(pcm);
        Ok(())
    }

    /// `zadzwon`: jawna komenda lokalnego właściciela jest
    /// zgodą na tę jedną transmisję zaproszenia.
    pub fn initiate_call(&mut self) -> Result<String, String> {
        self.sender_consent
            .authorize(TransmissionKind::ExplicitCall)
            .map_err(|error| error.to_string())?;
        let call_id = self
            .call
            .initiate(self.now)
            .map_err(|e| e.to_string())?;
        self.send_control_gated(
            TransmissionKind::ExplicitCall,
            ControlMessage::Invite {
                call_id: call_id.clone(),
            },
        )?;
        Ok(call_id)
    }

    /// Zaproszenie przychodzące. Automatyczna odpowiedź
    /// kontrolna (dzwonienie/zajęte/ponowna akceptacja) jest
    /// transmisją automatyczną: bez `zgoda wlacz` bramka
    /// jej nie wysyła (stan dzwonienia lokalnie zostaje,
    /// a jawne `odbierz`/`odrzuc` właściciela przechodzi
    /// zawsze).
    pub fn on_invite(&mut self, call_id: &str) -> InviteAction {
        let action = self.call.on_invite(call_id, self.now);
        let message = match action {
            InviteAction::Ring | InviteAction::Duplicate => {
                ControlMessage::Ringing {
                    call_id: call_id.to_string(),
                }
            }
            InviteAction::AcceptAgain => ControlMessage::Accept {
                call_id: call_id.to_string(),
            },
            InviteAction::Busy => ControlMessage::Busy {
                call_id: call_id.to_string(),
            },
        };
        let _ = self.send_control_gated(
            TransmissionKind::AutomaticControl,
            message,
        );
        action
    }

    /// `odbierz`: jawna komenda, zgoda na tę jedną transmisję.
    pub fn accept_call(&mut self) -> Result<String, String> {
        let call_id = self.call.accept().map_err(|e| e.to_string())?;
        self.send_control_gated(
            TransmissionKind::ExplicitControl,
            ControlMessage::Accept {
                call_id: call_id.clone(),
            },
        )?;
        self.flush_thoughts();
        Ok(call_id)
    }

    pub fn on_accept(&mut self, call_id: &str) -> bool {
        if self.call.on_accept(call_id) {
            self.flush_thoughts();
            true
        } else {
            false
        }
    }

    /// `odrzuc`: jawna komenda, zgoda na tę jedną transmisję.
    pub fn reject_call(&mut self) -> Result<String, String> {
        let call_id = self.call.reject().map_err(|e| e.to_string())?;
        self.send_control_gated(
            TransmissionKind::ExplicitControl,
            ControlMessage::Reject {
                call_id: call_id.clone(),
            },
        )?;
        self.thoughts.clear("połączenie odrzucone");
        self.reset_realtime();
        Ok(call_id)
    }

    /// `rozlacz`: jawna komenda, zgoda na tę jedną transmisję.
    pub fn end_call(&mut self) -> Option<String> {
        let call_id = self.call.end()?;
        let _ = self.send_control_gated(
            TransmissionKind::ExplicitControl,
            ControlMessage::End {
                call_id: call_id.clone(),
            },
        );
        self.thoughts.clear("połączenie zakończone");
        self.reset_realtime();
        Some(call_id)
    }

    pub fn on_remote_end(&mut self, call_id: &str) -> bool {
        if self.call.on_remote_end(call_id) {
            self.thoughts
                .clear("połączenie zakończone przez rozmówcę");
            self.reset_realtime();
            true
        } else {
            false
        }
    }

    /// Zegar sesji: timeout dzwonienia kończy połączenie,
    /// resetuje RTT (historia znika) i zamyka WebRTC, bez
    /// cichego wznowienia. Zwraca `true`, gdy połączenie
    /// wygasło.
    pub fn tick(&mut self, now: f64) -> bool {
        self.now = now;
        if self.call.tick(now) {
            self.reset_realtime();
            true
        } else {
            false
        }
    }

    /// Reset strumieni czasu rzeczywistego: RTT gaśnie po
    /// obu stronach lokalnie z historią, peer WebRTC jest
    /// zamykany. Ponowne uruchomienie tylko jawną komendą
    /// użytkownika w nowym zaakceptowanym połączeniu.
    fn reset_realtime(&mut self) {
        self.rtt.reset();
        self.close_webrtc();
    }

    /// Wiadomość tekstowa tylko do znajomego; nie otwiera audio.
    /// `wiadomosc` to jawna komenda: zgoda na tę jedną
    /// transmisję, także przy wyłączonej automatyce.
    pub fn send_text_message(
        &mut self,
        text: &str,
    ) -> Result<ChatMessage, String> {
        let cleaned = text.trim().to_string();
        if cleaned.is_empty() {
            return Err("Pusta wiadomość.".to_string());
        }
        if cleaned.chars().count() > MAX_TEXT_MESSAGE_CHARS {
            return Err(format!(
                "Wiadomość za długa (maks. {MAX_TEXT_MESSAGE_CHARS} znaków)."
            ));
        }
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: wiadomość tylko do aktywnego \
                 znajomego z książki.",
                self.peer_id
            ));
        }
        self.sender_consent
            .authorize(TransmissionKind::ExplicitMessage)
            .map_err(|error| error.to_string())?;
        let message = ChatMessage {
            from: self.book.self_user.id.clone(),
            to: self.peer_id.clone(),
            text: cleaned.clone(),
            direction: "out",
        };
        self.messages.push(message.clone());
        self.last_text_message = Some(cleaned.clone());
        self.send_control_gated(
            TransmissionKind::ExplicitMessage,
            ControlMessage::Text { text: cleaned },
        )?;
        Ok(message)
    }

    /// Ponowna wysyłka ostatniej wiadomości tekstowej przez
    /// mechanizm automatyczny / w tle. Wymaga świadomego
    /// `zgoda wlacz`: bez niego bramka blokuje i nic nie
    /// wychodzi. `zgoda wylacz` kasuje zapamiętaną
    /// wiadomość, więc po ponownym włączeniu ponowna
    /// wysyłka nie wraca po cichu.
    pub fn resend_last_text_automatically(
        &mut self,
    ) -> Result<ChatMessage, String> {
        self.sender_consent
            .authorize(TransmissionKind::Retry)
            .map_err(|error| error.to_string())?;
        let text = self.last_text_message.clone().ok_or_else(|| {
            "Brak wiadomości do ponownej wysyłki.".to_string()
        })?;
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: wiadomość tylko do aktywnego \
                 znajomego z książki.",
                self.peer_id
            ));
        }
        let message = ChatMessage {
            from: self.book.self_user.id.clone(),
            to: self.peer_id.clone(),
            text: text.clone(),
            direction: "out",
        };
        self.messages.push(message.clone());
        self.send_control_gated(
            TransmissionKind::Retry,
            ControlMessage::Text { text },
        )?;
        Ok(message)
    }

    /// Myśl jako tekst: dzwoni do znajomego, czeka w kolejce na
    /// akceptację, po odebraniu rozmówca słyszy ją głosem nadawcy.
    /// `mysl` to jawna komenda: zgoda na tę jedną transmisję
    /// (zaproszenie i wypowiedzenie po akceptacji), także
    /// przy wyłączonej automatyce. Myśl w kolejce niesie tę
    /// jednorazową zgodę.
    pub fn send_thought(
        &mut self,
        text: &str,
    ) -> Result<ThoughtDelivery, String> {
        let cleaned = validate_thought_text(text)?;
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: myśl może pójść tylko do \
                 aktywnego znajomego (friend+enabled) z książki.",
                self.peer_id
            ));
        }
        self.sender_consent
            .authorize(TransmissionKind::ExplicitThought)
            .map_err(|error| error.to_string())?;
        if self.call.state == CallState::Idle {
            self.initiate_call()?;
        }
        // Kolejka woła deliver tylko po akceptacji; pożyczki pól
        // rozdzielamy, wyjmując kolejkę na czas zgłoszenia.
        let mut queue = std::mem::take(&mut self.thoughts);
        let audio_allowed = self.call.audio_allowed();
        let now = self.now;
        let peer_id = self.peer_id.clone();
        let result = {
            let session = &mut *self;
            queue.submit_with_explicit_consent(
                &cleaned,
                &peer_id,
                true,
                audio_allowed,
                now,
                &mut |thought| {
                    session.deliver_spoken_text(
                        thought,
                        TransmissionKind::ExplicitThought,
                    )
                },
            )
        };
        self.thoughts = queue;
        result
    }

    /// Opróżnianie kolejki myśli przy akceptacji połączenia:
    /// myśli z jednorazową zgodą jawnej komendy `mysl` idą
    /// jako dokończenie jawnej transmisji, myśli bez takiej
    /// zgody tylko przy świadomie włączonej automatyce.
    fn flush_thoughts(&mut self) {
        let automatic = self.sender_consent.automatic_enabled();
        let kind = if automatic {
            TransmissionKind::QueuedThought
        } else {
            TransmissionKind::ExplicitThought
        };
        let mut queue = std::mem::take(&mut self.thoughts);
        let audio_allowed = self.call.audio_allowed();
        let now = self.now;
        {
            let session = &mut *self;
            queue.flush_consented(
                audio_allowed,
                now,
                automatic,
                &mut |thought| {
                    session.deliver_spoken_text(thought, kind)
                },
            );
        }
        self.thoughts = queue;
    }

    /// Opróżnianie kolejki myśli przez mechanizm automatyczny
    /// / w tle (po czasie, nie przy akceptacji). Wymaga
    /// świadomego `zgoda wlacz`: bez niego bramka blokuje,
    /// nic nie wychodzi i kolejka zostaje bez zmian.
    /// Samo włączenie automatyki tego nie wywołuje.
    pub fn flush_queued_thoughts_automatically(
        &mut self,
    ) -> Result<Vec<ThoughtDelivery>, String> {
        self.sender_consent
            .authorize(TransmissionKind::QueuedThought)
            .map_err(|error| error.to_string())?;
        let mut queue = std::mem::take(&mut self.thoughts);
        let audio_allowed = self.call.audio_allowed();
        let now = self.now;
        let deliveries = {
            let session = &mut *self;
            queue.flush_consented(
                audio_allowed,
                now,
                true,
                &mut |thought| {
                    session.deliver_spoken_text(
                        thought,
                        TransmissionKind::QueuedThought,
                    )
                },
            )
        };
        self.thoughts = queue;
        Ok(deliveries)
    }

    /// Wypowiada tekst w zaakceptowanym połączeniu; zwraca tryb.
    /// Sklonowany głos nadawcy -> tekst/TTS systemowy u odbiorcy.
    /// Bramka zgody nadawcy sprawdzana przed syntezą i przed
    /// każdą wysyłką do transportu; bez zgody zwraca
    /// `"blocked"` i nic nie wysyła.
    fn deliver_spoken_text(
        &mut self,
        text: &str,
        kind: TransmissionKind,
    ) -> &'static str {
        if self.sender_consent.authorize(kind).is_err() {
            return "blocked";
        }
        let call_id = self.call.call_id.clone().unwrap_or_default();
        let pcm = match (&self.voice_profile, self.synthesizer.available())
        {
            (Some(profile), true) => {
                let profile = profile.clone();
                self.synthesizer.synthesize_pcm16(text, &profile)
            }
            _ => None,
        };
        match pcm {
            Some(pcm) => {
                let _ = self.send_control_gated(
                    kind,
                    ControlMessage::Message {
                        call_id,
                        text: text.to_string(),
                        voice: true,
                    },
                );
                // Ramki audio idą transportem do odbiorcy; jego
                // kanał (V2K/słuchawki) dostarcza je po jego stronie.
                for frame in pcm.chunks(640) {
                    let _ = self.send_audio_frame_gated(kind, frame);
                }
                "cloned_voice"
            }
            None => {
                let _ = self.send_control_gated(
                    kind,
                    ControlMessage::Message {
                        call_id,
                        text: text.to_string(),
                        voice: false,
                    },
                );
                "system_tts"
            }
        }
    }

    // -- RTT: tekst na żywo znak po znaku --------------------

    /// Status RTT sesji (local/peer, bieżące linie, historia
    /// tylko w sesji).
    pub fn rtt_status(&self) -> RttStatus {
        self.rtt.status()
    }

    /// Snapshot odbieranego tekstu na żywo rozmówcy.
    pub fn rtt_snapshot(&self) -> RttSnapshot {
        self.rtt.snapshot()
    }

    /// `rtt wlacz/wylacz`: jawne włączenie przez lokalnego
    /// właściciela jest zgodą nadawcy na ten strumień
    /// (`TransmissionKind::ExplicitRtt`) do wyłączenia,
    /// rozłączenia albo `zgoda wylacz`.
    ///
    /// Włączenie tylko w zaakceptowanym połączeniu ze
    /// znajomym; przed akceptacją błąd i nic nie wychodzi.
    /// Włączenie/wyłączenie w połączeniu wysyła
    /// `ControlMessage::RttState`. Wyłączenie zatrzymuje
    /// strumień natychmiast i czyści bieżący tekst, historię
    /// i bufory lokalnie. Domyślnie RTT jest wyłączony u obu
    /// stron i automatyczny RTT w tle nie istnieje: wysyłka
    /// wymaga włączenia u obu końców.
    pub fn set_rtt_enabled(
        &mut self,
        enabled: bool,
    ) -> Result<RttStatus, String> {
        if enabled {
            if self.rtt.local_enabled() {
                return Ok(self.rtt.status());
            }
            if !self.audio_allowed() {
                return Err(
                    "RTT tylko w zaakceptowanym połączeniu:                      najpierw zadzwon do znajomego i poczekaj                      na akceptację. Nic nie wysłano."
                        .to_string(),
                );
            }
            if !self.book.can_connect(&self.peer_id) {
                return Err(format!(
                    "Brak połączenia z {}: RTT tylko do                      aktywnego znajomego z książki. Nic nie                      wysłano.",
                    self.peer_id
                ));
            }
            self.sender_consent
                .authorize(TransmissionKind::ExplicitRtt)
                .map_err(|error| error.to_string())?;
            self.rtt.set_local_enabled(true);
            let call_id = self.call.call_id.clone().unwrap_or_default();
            self.send_control_gated(
                TransmissionKind::ExplicitRtt,
                ControlMessage::RttState {
                    call_id,
                    enabled: true,
                },
            )?;
        } else {
            let was_enabled = self.rtt.local_enabled()
                || self.rtt.peer_enabled();
            self.rtt.set_local_enabled(false);
            if was_enabled && self.audio_allowed() {
                if let Some(call_id) = self.call.call_id.clone() {
                    self.send_control_gated(
                        TransmissionKind::ExplicitRtt,
                        ControlMessage::RttState {
                            call_id,
                            enabled: false,
                        },
                    )?;
                }
            }
        }
        Ok(self.rtt.status())
    }

    /// Stan RTT zgłoszony przez rozmówcę (`rtt_state`).
    /// Przyjmowany tylko w zaakceptowanym połączeniu ze
    /// znajomym; inaczej `false` i nic się nie zmienia.
    /// Wyłączenie przez odbiorcę blokuje wysyłkę natychmiast
    /// (jego bieżąca linia znika, historia sesji zostaje do
    /// rozłączenia).
    pub fn on_rtt_state(&mut self, enabled: bool) -> bool {
        if !self.audio_allowed()
            || !self.book.can_connect(&self.peer_id)
        {
            return false;
        }
        self.rtt.set_peer_enabled(enabled);
        true
    }

    fn check_rtt_can_send(&self) -> Result<String, String> {
        if !self.audio_allowed() {
            return Err(
                "RTT tylko w zaakceptowanym połączeniu: nic                  nie wysłano."
                    .to_string(),
            );
        }
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: RTT tylko do aktywnego                  znajomego z książki. Nic nie wysłano.",
                self.peer_id
            ));
        }
        if !self.rtt.local_enabled() {
            return Err(
                "RTT wyłączony u Ciebie: włącz jawną komendą                  rtt wlacz. Nic nie wysłano."
                    .to_string(),
            );
        }
        if !self.rtt.peer_enabled() {
            return Err(
                "RTT wyłączony u rozmówcy: wysyłka tylko, gdy                  oba końce włączyły RTT. Nic nie wysłano."
                    .to_string(),
            );
        }
        self.sender_consent
            .authorize(TransmissionKind::ExplicitRtt)
            .map_err(|error| error.to_string())?;
        Ok(self.call.call_id.clone().unwrap_or_default())
    }

    fn send_rtt_frame(
        &mut self,
        frame: RttFrame,
        telemetry_length: usize,
    ) -> Result<(), String> {
        self.telemetry
            .record_rtt_frame("out", telemetry_length);
        self.send_control_gated(
            TransmissionKind::ExplicitRtt,
            ControlMessage::from(frame),
        )
    }

    /// Tekst na żywo znak po znaku: ramki insert maks. 32
    /// znaki, limit bieżącej linii 1000 znaków i tempo maks.
    /// 100 znaków/s wg zegara sesji (`set_now`). Nadmiar =
    /// błąd i nic nie wychodzi dla tego wywołania. Zwraca
    /// liczbę wysłanych znaków.
    pub fn send_rtt_text(
        &mut self,
        text: &str,
    ) -> Result<usize, String> {
        let call_id = self.check_rtt_can_send()?;
        let frames =
            self.rtt.make_insert_frames(&call_id, text, self.now)?;
        let sent: usize =
            frames.iter().map(|f| f.text.chars().count()).sum();
        for frame in frames {
            let length = frame.text.chars().count();
            self.send_rtt_frame(frame, length)?;
        }
        Ok(sent)
    }

    /// Backspace na żywo: usuwa `count` znaków bieżącej linii
    /// u rozmówcy (przycinane do długości linii). Zwraca
    /// liczbę faktycznie usuniętych znaków.
    pub fn send_rtt_backspace(
        &mut self,
        count: usize,
    ) -> Result<usize, String> {
        let call_id = self.check_rtt_can_send()?;
        let frame = self.rtt.make_backspace_frame(&call_id, count);
        let removed = frame.count;
        self.send_rtt_frame(frame, removed)?;
        Ok(removed)
    }

    /// Newline na żywo: zamyka bieżącą linię do historii
    /// sesji u rozmówcy. Zwraca 1 (jedna ramka).
    pub fn send_rtt_newline(&mut self) -> Result<usize, String> {
        let call_id = self.check_rtt_can_send()?;
        let frame = self.rtt.make_newline_frame(&call_id);
        self.send_rtt_frame(frame, 0)?;
        Ok(1)
    }

    /// Clear na żywo: czyści bieżącą linię u rozmówcy
    /// (historia sesji zostaje). Zwraca 1 (jedna ramka).
    pub fn send_rtt_clear(&mut self) -> Result<usize, String> {
        let call_id = self.check_rtt_can_send()?;
        let frame = self.rtt.make_clear_frame(&call_id);
        self.send_rtt_frame(frame, 0)?;
        Ok(1)
    }

    /// Odebrana ramka RTT rozmówcy. Tylko peer friend+enabled
    /// tej sesji, w zaakceptowanym połączeniu i przy lokalnie
    /// włączonym RTT; inaczej `None` i nic się nie zmienia.
    /// Duplikaty są odrzucane, kolejność odtwarza bufor
    /// (ramka z przyszłości czeka na brakującą; duża luka =
    /// przeskok do najstarszej z bufora). Zwraca snapshot
    /// bieżącej linii i historii po zastosowaniu ramek albo
    /// `None`, gdy ramka była duplikatem / czeka w buforze.
    pub fn receive_rtt_frame(
        &mut self,
        sender_selector: &str,
        frame: RttFrame,
    ) -> Option<RttSnapshot> {
        let sender_is_peer = self
            .book
            .require_friend(sender_selector)
            .map(|user| user.id == self.peer_id)
            .unwrap_or(false);
        if !sender_is_peer
            || !self.audio_allowed()
            || !self.rtt.local_enabled()
            || self.call.call_id.as_deref()
                != Some(frame.call_id.as_str())
        {
            return None;
        }
        let (snapshot, applied_lengths) =
            self.rtt.apply_frame(frame)?;
        for length in applied_lengths {
            self.telemetry.record_rtt_frame("in", length);
        }
        Some(snapshot)
    }

    // -- WebRTC: interfejs bez prawdziwego stosu -------------

    /// Konfiguracja ICE WebRTC wyłącznie od użytkownika
    /// (domyślnie pusta lista, żaden obcy serwer STUN/TURN).
    pub fn webrtc_config(&self) -> &WebRtcConfig {
        &self.webrtc_config
    }

    /// Ustawienie serwerów STUN/TURN przez lokalnego
    /// właściciela. Samo ustawienie nic nie wysyła i z nikim
    /// się nie łączy; w trakcie aktywnego WebRTC zmiana jest
    /// odrzucana (najpierw zamknij/rozłącz).
    pub fn set_webrtc_config(
        &mut self,
        config: WebRtcConfig,
    ) -> Result<(), String> {
        config.validate()?;
        if matches!(
            self.webrtc.as_ref().map(|peer| peer.state()),
            Some(WebRtcState::Connecting | WebRtcState::Connected)
        ) {
            return Err(
                "WebRTC aktywny: konfiguracji ICE nie zmieniam                  w trakcie strumienia."
                    .to_string(),
            );
        }
        self.webrtc_config = config;
        Ok(())
    }

    /// Status WebRTC sesji (stan, liczba serwerów ICE
    /// użytkownika, backend; prawdziwy stos w Ruście bez
    /// crates.io jest niedostępny — `real_stack_available`
    /// zawsze `false`).
    pub fn webrtc_status(&self) -> WebRtcStatus {
        WebRtcStatus {
            state: self
                .webrtc
                .as_ref()
                .map(|peer| peer.state())
                .unwrap_or(WebRtcState::Idle),
            ice_server_count: self.webrtc_config.ice_servers.len(),
            backend: self
                .webrtc
                .as_ref()
                .map(|peer| peer.backend_name()),
            real_stack_available: false,
            local_sdp_present: self
                .webrtc
                .as_ref()
                .map(|peer| peer.local_sdp_present())
                .unwrap_or(false),
            remote_sdp_present: self
                .webrtc
                .as_ref()
                .map(|peer| peer.remote_sdp_present())
                .unwrap_or(false),
            ice_candidates_received: self
                .webrtc
                .as_ref()
                .map(|peer| peer.ice_candidates_received())
                .unwrap_or(0),
        }
    }

    /// Jawne uruchomienie WebRTC przez lokalnego właściciela
    /// na fałszywym backendzie (jedyny w rdzeniu Rust bez
    /// crates.io; prawdziwy stos nie istnieje). Zgoda
    /// nadawcy na ten strumień
    /// (`TransmissionKind::ExplicitWebRtc`) do zamknięcia,
    /// rozłączenia albo `zgoda wylacz`.
    pub fn start_webrtc(&mut self) -> Result<WebRtcStatus, String> {
        self.start_webrtc_with_backend(Box::new(
            FakeWebRtcBackend::new(),
        ))
    }

    /// Jak [`Session::start_webrtc`], z wstrzykniętym
    /// backendem (miejsce na prawdziwy stos, gdy będzie).
    /// Tylko w zaakceptowanym połączeniu ze znajomym; przed
    /// akceptacją błąd i nic nie wychodzi. Samo uruchomienie
    /// nic nie wysyła — offer/answer/ICE idą osobnymi
    /// metodami sygnalizacji.
    pub fn start_webrtc_with_backend(
        &mut self,
        backend: Box<dyn WebRtcBackend>,
    ) -> Result<WebRtcStatus, String> {
        if matches!(
            self.webrtc.as_ref().map(|peer| peer.state()),
            Some(WebRtcState::Connecting | WebRtcState::Connected)
        ) {
            return Err(
                "WebRTC już aktywny w tej sesji.".to_string()
            );
        }
        if !self.audio_allowed() {
            return Err(
                "WebRTC tylko w zaakceptowanym połączeniu:                  najpierw zadzwon do znajomego i poczekaj na                  akceptację. Nic nie wysłano."
                    .to_string(),
            );
        }
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: WebRTC tylko do                  aktywnego znajomego z książki. Nic nie                  wysłano.",
                self.peer_id
            ));
        }
        self.sender_consent
            .authorize(TransmissionKind::ExplicitWebRtc)
            .map_err(|error| error.to_string())?;
        self.webrtc = Some(WebRtcPeer::new(backend));
        Ok(self.webrtc_status())
    }

    fn check_webrtc_can_signal(&self) -> Result<String, String> {
        if !self.audio_allowed() {
            return Err(
                "Sygnalizacja WebRTC tylko w zaakceptowanym                  połączeniu: nic nie wysłano."
                    .to_string(),
            );
        }
        if !self.book.can_connect(&self.peer_id) {
            return Err(format!(
                "Brak połączenia z {}: sygnalizacja WebRTC                  tylko do aktywnego znajomego z książki. Nic                  nie wysłano.",
                self.peer_id
            ));
        }
        match self.webrtc.as_ref().map(|peer| peer.state()) {
            Some(WebRtcState::Connecting | WebRtcState::Connected) => {
            }
            _ => {
                return Err(
                    "WebRTC nieuruchomiony: najpierw jawne                      uruchomienie przez użytkownika (zgoda na                      strumień). Nic nie wysłano."
                        .to_string(),
                );
            }
        }
        self.sender_consent
            .authorize(TransmissionKind::ExplicitWebRtc)
            .map_err(|error| error.to_string())?;
        Ok(self.call.call_id.clone().unwrap_or_default())
    }

    fn send_webrtc_signal(
        &mut self,
        call_id: String,
        signal: WebRtcSignal,
    ) -> Result<(), String> {
        signal.validate()?;
        self.send_control_gated(
            TransmissionKind::ExplicitWebRtc,
            ControlMessage::WebRtcSignal { call_id, signal },
        )
    }

    /// SDP offer do znajomego transportem sesji. Wymaga
    /// jawnego uruchomienia WebRTC i zaakceptowanego
    /// połączenia; inaczej błąd i nic nie wychodzi.
    pub fn send_webrtc_offer(&mut self) -> Result<String, String> {
        let call_id = self.check_webrtc_can_signal()?;
        let config = self.webrtc_config.clone();
        let sdp = self
            .webrtc
            .as_mut()
            .expect("check_webrtc_can_signal sprawdził peer")
            .create_offer(&config)?;
        self.send_webrtc_signal(
            call_id,
            WebRtcSignal::Offer { sdp: sdp.clone() },
        )?;
        Ok(sdp)
    }

    /// Kandydat ICE do znajomego transportem sesji; reguły
    /// jak przy offer.
    pub fn send_webrtc_ice_candidate(
        &mut self,
        candidate: &str,
    ) -> Result<(), String> {
        let call_id = self.check_webrtc_can_signal()?;
        validate_ice_candidate(candidate)?;
        self.send_webrtc_signal(
            call_id,
            WebRtcSignal::IceCandidate {
                candidate: candidate.to_string(),
            },
        )
    }

    /// Odebrana sygnalizacja WebRTC rozmówcy. Tylko peer
    /// friend+enabled tej sesji, w zaakceptowanym połączeniu,
    /// przy lokalnie uruchomionym WebRTC (jawna zgoda na
    /// strumień) i zgodnym `call_id`; inaczej błąd i nic się
    /// nie zmienia ani nie wychodzi. Offer generuje answer
    /// wysyłany z powrotem do znajomego (zwracany jako
    /// `Some(signal)`); answer/ICE zwracają `None`.
    pub fn receive_webrtc_signal(
        &mut self,
        sender_selector: &str,
        call_id: &str,
        signal: WebRtcSignal,
    ) -> Result<Option<WebRtcSignal>, String> {
        let sender_is_peer = self
            .book
            .require_friend(sender_selector)
            .map(|user| user.id == self.peer_id)
            .unwrap_or(false);
        if !sender_is_peer {
            return Err(
                "Sygnalizacja WebRTC od obcego albo nieznajomego:                  odrzucona, nic nie wysłano."
                    .to_string(),
            );
        }
        if self.call.call_id.as_deref() != Some(call_id) {
            return Err(
                "Sygnalizacja WebRTC dla innego połączenia:                  odrzucona, nic nie wysłano."
                    .to_string(),
            );
        }
        let own_call_id = self.check_webrtc_can_signal()?;
        signal.validate()?;
        let config = self.webrtc_config.clone();
        let peer = self
            .webrtc
            .as_mut()
            .expect("check_webrtc_can_signal sprawdził peer");
        match signal {
            WebRtcSignal::Offer { sdp } => {
                let answer = peer.accept_offer(&config, &sdp)?;
                let answer_signal =
                    WebRtcSignal::Answer { sdp: answer };
                self.send_webrtc_signal(
                    own_call_id,
                    answer_signal.clone(),
                )?;
                Ok(Some(answer_signal))
            }
            WebRtcSignal::Answer { sdp } => {
                peer.accept_answer(&sdp)?;
                Ok(None)
            }
            WebRtcSignal::IceCandidate { candidate } => {
                peer.add_ice_candidate(&candidate)?;
                Ok(None)
            }
        }
    }

    /// Zamknięcie WebRTC przez lokalnego właściciela (też
    /// przy rozłączeniu i `zgoda wylacz`). Bez cichego
    /// wznowienia: ponowne uruchomienie tylko jawną komendą
    /// w zaakceptowanym połączeniu. Zwraca, czy peer był
    /// aktywny.
    pub fn close_webrtc(&mut self) -> bool {
        match self.webrtc.as_mut() {
            Some(peer)
                if peer.state() != WebRtcState::Closed =>
            {
                peer.close();
                true
            }
            _ => false,
        }
    }

    /// Ramka audio z WebRTC: dostarczenie kanałem odbiorcy
    /// (słuchawki/V2K, wyciszenie w każdej chwili) z bramką
    /// znajomy + akceptacja, jak pozostałe ramki głosu;
    /// dodatkowo WebRTC musi być połączony.
    pub fn receive_webrtc_audio(
        &mut self,
        sender_id: &str,
        pcm: &[u8],
    ) -> crate::voice_delivery::DeliveryResult {
        if self.webrtc_status().state != WebRtcState::Connected {
            return crate::voice_delivery::DeliveryResult {
                status: "blocked",
                channel: self.voice_router.preferred,
                reason: Some(
                    "WebRTC niepołączony: audio zablokowane."
                        .to_string(),
                ),
            };
        }
        self.receive_audio_frame(sender_id, pcm)
    }

    /// Odebrana ramka głosu: dostarczenie kanałem odbiorcy
    /// (V2K/słuchawki) z bramką znajomy + akceptacja + wyciszenie.
    pub fn receive_audio_frame(
        &mut self,
        sender_id: &str,
        pcm: &[u8],
    ) -> crate::voice_delivery::DeliveryResult {
        let can_connect = sender_id == self.peer_id
            && self.book.can_connect(sender_id);
        self.voice_router.deliver_pcm(
            pcm,
            sender_id,
            can_connect,
            self.call.audio_allowed(),
        )
    }
}
