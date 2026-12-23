//! Sesja 1:1 ze znajomym: połączenie, wiadomości tekstowe,
//! przepływ myśli i kanał głosu odbiorcy. Odpowiednik rdzenia
//! klasy Communicator z communicator.py (bez sieci i audio
//! sprzętowego — transport i syntezator są interfejsami).

use crate::address_book::{AddressBook, BookError};
use crate::call::{CallManager, CallState, InviteAction};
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
    now: f64,
}

impl<T: Transport, S: VoiceSynthesizer> Session<T, S> {
    /// Sesja tylko dla friend+enabled; obcy jest odrzucany od razu.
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

    pub fn initiate_call(&mut self) -> Result<String, String> {
        let call_id = self
            .call
            .initiate(self.now)
            .map_err(|e| e.to_string())?;
        self.transport.send_control(ControlMessage::Invite {
            call_id: call_id.clone(),
        });
        Ok(call_id)
    }

    pub fn on_invite(&mut self, call_id: &str) -> InviteAction {
        let action = self.call.on_invite(call_id, self.now);
        match action {
            InviteAction::Ring | InviteAction::Duplicate => {
                self.transport.send_control(ControlMessage::Ringing {
                    call_id: call_id.to_string(),
                });
            }
            InviteAction::AcceptAgain => {
                self.transport.send_control(ControlMessage::Accept {
                    call_id: call_id.to_string(),
                });
            }
            InviteAction::Busy => {
                self.transport.send_control(ControlMessage::Busy {
                    call_id: call_id.to_string(),
                });
            }
        }
        action
    }

    pub fn accept_call(&mut self) -> Result<String, String> {
        let call_id = self.call.accept().map_err(|e| e.to_string())?;
        self.transport.send_control(ControlMessage::Accept {
            call_id: call_id.clone(),
        });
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

    pub fn reject_call(&mut self) -> Result<String, String> {
        let call_id = self.call.reject().map_err(|e| e.to_string())?;
        self.transport.send_control(ControlMessage::Reject {
            call_id: call_id.clone(),
        });
        self.thoughts.clear("połączenie odrzucone");
        Ok(call_id)
    }

    pub fn end_call(&mut self) -> Option<String> {
        let call_id = self.call.end()?;
        self.transport.send_control(ControlMessage::End {
            call_id: call_id.clone(),
        });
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
        let message = ChatMessage {
            from: self.book.self_user.id.clone(),
            to: self.peer_id.clone(),
            text: cleaned.clone(),
            direction: "out",
        };
        self.messages.push(message.clone());
        self.transport
            .send_control(ControlMessage::Text { text: cleaned });
        Ok(message)
    }

    /// Myśl jako tekst: dzwoni do znajomego, czeka w kolejce na
    /// akceptację, po odebraniu rozmówca słyszy ją głosem nadawcy.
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
            queue.submit(
                &cleaned,
                &peer_id,
                true,
                audio_allowed,
                now,
                &mut |thought| session.deliver_spoken_text(thought),
            )
        };
        self.thoughts = queue;
        result
    }

    fn flush_thoughts(&mut self) {
        let mut queue = std::mem::take(&mut self.thoughts);
        let audio_allowed = self.call.audio_allowed();
        let now = self.now;
        {
            let session = &mut *self;
            queue.flush(audio_allowed, now, &mut |thought| {
                session.deliver_spoken_text(thought)
            });
        }
        self.thoughts = queue;
    }

    /// Wypowiada tekst w zaakceptowanym połączeniu; zwraca tryb.
    /// Sklonowany głos nadawcy -> tekst/TTS systemowy u odbiorcy.
    fn deliver_spoken_text(&mut self, text: &str) -> &'static str {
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
                self.transport.send_control(ControlMessage::Message {
                    call_id,
                    text: text.to_string(),
                    voice: true,
                });
                // Ramki audio idą transportem do odbiorcy; jego
                // kanał (V2K/słuchawki) dostarcza je po jego stronie.
                for frame in pcm.chunks(640) {
                    self.transport.send_audio_frame(frame);
                }
                "cloned_voice"
            }
            None => {
                self.transport.send_control(ControlMessage::Message {
                    call_id,
                    text: text.to_string(),
                    voice: false,
                });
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
