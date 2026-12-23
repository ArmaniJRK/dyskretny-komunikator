//! Interfejs transportu sieciowego.
//!
//! Kryptografia sieciowa z Pythona (AES-256-GCM, X25519, UDP,
//! Tor, Redis) NIE jest jeszcze przeportowana: bez zależności
//! z crates.io nie da się jej tu zweryfikować testami, więc port
//! zostawia interfejs transportu i implementację w pamięci do
//! testów. Nie udajemy kompletnego portu 1:1 — lista braków
//! jest w rust/README.md.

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
