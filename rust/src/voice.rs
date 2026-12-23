//! Profil głosu nadawcy i interfejs syntezatora TTS.
//! Odpowiednik voice_clone.py na poziomie interfejsu: synteza
//! lokalnie u nadawcy jego własnym, sklonowanym głosem; próbka
//! głosu nigdy nie leci do odbiorcy. Prawdziwa integracja
//! z Fish Audio nie jest jeszcze przeportowana (patrz README).

/// Ustalony, sklonowany profil głosu użytkownika (immutable default).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SenderVoiceProfile {
    pub user_id: String,
    pub display_name: String,
}

impl SenderVoiceProfile {
    pub fn new(user_id: &str, display_name: &str) -> Self {
        SenderVoiceProfile {
            user_id: user_id.to_lowercase(),
            display_name: display_name.to_string(),
        }
    }

    pub fn label(&self) -> String {
        format!("{}.voice", self.user_id)
    }
}

/// Syntezator mowy głosem nadawcy: tekst -> ramki PCM16.
/// Zwraca None, gdy synteza jest niedostępna (brak profilu,
/// brak klucza, błąd) — wtedy działa fallback tekst/TTS.
pub trait VoiceSynthesizer {
    fn available(&self) -> bool;
    fn synthesize_pcm16(
        &mut self,
        text: &str,
        profile: &SenderVoiceProfile,
    ) -> Option<Vec<u8>>;
}

/// Brak syntezatora: zawsze fallback na tekst/TTS systemowy.
pub struct NoSynthesizer;

impl VoiceSynthesizer for NoSynthesizer {
    fn available(&self) -> bool {
        false
    }
    fn synthesize_pcm16(
        &mut self,
        _text: &str,
        _profile: &SenderVoiceProfile,
    ) -> Option<Vec<u8>> {
        None
    }
}
