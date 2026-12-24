//! Interfejs transportu sieciowego.
//!
//! Kryptografia sieciowa z Pythona (AES-256-GCM, X25519, UDP,
//! Tor, Redis) NIE jest jeszcze przeportowana: bez zależności
//! z crates.io nie da się jej tu zweryfikować testami, więc port
//! zostawia interfejs transportu i implementację w pamięci do
//! testów. Nie udajemy kompletnego portu 1:1 — lista braków
//! jest w rust/README.md.
//!
//! Ramki RTT (`Rtt`/`RttState`, patrz `rtt.rs`) i sygnalizacja
//! WebRTC (`WebRtcSignal`, patrz `webrtc.rs`) idą tym samym
//! transportem sesji, tylko do znajomego po akceptacji
//! połączenia; reguły egzekwuje sesja.

use crate::rtt::{RttFrame, RttOp};
use crate::webrtc::WebRtcSignal;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ControlMessage {
    Invite { call_id: String },
    Ringing { call_id: String },
    Accept { call_id: String },
    Reject { call_id: String },
    Busy { call_id: String },
    End { call_id: String },
    /// Tekst mówiony (powiedz / myśl po akceptacji).
    Message {
        call_id: String,
        text: String,
        voice: bool,
    },
    /// Wiadomość tekstowa (bez połączenia głosowego).
    Text { text: String },
    /// Stan RTT nadawcy (`rtt wlacz/wylacz`): jawne włączenie
    /// jest zgodą na strumień tekstu na żywo, wyłączenie
    /// zatrzymuje go natychmiast u drugiej strony.
    RttState { call_id: String, enabled: bool },
    /// Ramka RTT: tekst na żywo znak po znaku w zaakceptowanym
    /// połączeniu. Dla operacji backspace pole `text` koduje
    /// liczbę znaków jako liczbę dziesiętną (np. `"3"`), bo
    /// ramka kontrolna ma tylko te cztery pola; konwersja
    /// z/do [`RttFrame`] poniżej.
    Rtt {
        call_id: String,
        seq: u64,
        op: RttOp,
        text: String,
    },
    /// Sygnalizacja WebRTC (SDP offer/answer, kandydat ICE)
    /// tylko do znajomego po akceptacji połączenia; prawdziwy
    /// stos WebRTC w rdzeniu Rust nie istnieje (patrz
    /// `webrtc.rs`), to interfejs i fałszywy backend.
    WebRtcSignal {
        call_id: String,
        signal: WebRtcSignal,
    },
}

impl From<RttFrame> for ControlMessage {
    fn from(frame: RttFrame) -> Self {
        let text = match frame.op {
            RttOp::Insert => frame.text,
            RttOp::Backspace => frame.count.to_string(),
            RttOp::Newline | RttOp::Clear => String::new(),
        };
        ControlMessage::Rtt {
            call_id: frame.call_id,
            seq: frame.seq,
            op: frame.op,
            text,
        }
    }
}

impl TryFrom<ControlMessage> for RttFrame {
    type Error = String;

    fn try_from(message: ControlMessage) -> Result<Self, String> {
        match message {
            ControlMessage::Rtt {
                call_id,
                seq,
                op,
                text,
            } => Ok(match op {
                RttOp::Insert => RttFrame::insert(&call_id, seq, &text),
                RttOp::Backspace => RttFrame::backspace(
                    &call_id,
                    seq,
                    text.trim().parse::<usize>().unwrap_or(0),
                ),
                RttOp::Newline => RttFrame::newline(&call_id, seq),
                RttOp::Clear => RttFrame::clear(&call_id, seq),
            }),
            _ => Err("To nie jest ramka RTT.".to_string()),
        }
    }
}

/// Transport pakietów kontrolnych i ramek audio do znajomego.
pub trait Transport {
    fn send_control(&mut self, message: ControlMessage);
    fn send_audio_frame(&mut self, pcm: &[u8]);
}

/// Transport w pamięci: zapisuje wysłane pakiety (testy, demo CLI).
#[derive(Default)]
pub struct InMemoryTransport {
    pub control: Vec<ControlMessage>,
    pub audio_frames: Vec<Vec<u8>>,
}

impl InMemoryTransport {
    pub fn new() -> Self {
        Self::default()
    }
}

impl Transport for InMemoryTransport {
    fn send_control(&mut self, message: ControlMessage) {
        self.control.push(message);
    }
    fn send_audio_frame(&mut self, pcm: &[u8]) {
        self.audio_frames.push(pcm.to_vec());
    }
}
