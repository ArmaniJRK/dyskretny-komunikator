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

use crate::address_book::{AddressBook, BookError};
use crate::call::{CallManager, CallState, InviteAction};
use crate::sender_consent::{SenderConsentGate, TransmissionKind};
use crate::thought::{validate_thought_text, ThoughtDelivery, ThoughtQueue};
use crate::transport::{ControlMessage, Transport};
use crate::voice::{SenderVoiceProfile, VoiceSynthesizer};
use crate::voice_delivery::VoiceDeliveryRouter;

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
        Some(call_id)
    }

    pub fn on_remote_end(&mut self, call_id: &str) -> bool {
        if self.call.on_remote_end(call_id) {
            self.thoughts
                .clear("połączenie zakończone przez rozmówcę");
            true
        } else {
            false
        }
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
