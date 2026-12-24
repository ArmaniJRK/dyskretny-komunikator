//! Profil głosu nadawcy i interfejs syntezatora TTS.
//! Fish Audio API i reguły próbki sesyjnej są w fish_audio.rs.
//! Adapter niżej dekoduje MP3 do PCM16 dla istniejącego routera audio.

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

/// Adapter Fish Audio -> PCM16 mono 16 kHz dla routera głosu.
/// Wymaga lokalnego programu ffmpeg; gdy go brakuje lub API zawiedzie,
/// zwraca None i pozwala aplikacji użyć systemowego TTS/fallbacku.
pub struct FishAudioPcmSynthesizer<T: crate::fish_audio::FishAudioTransport> {
    pub client: crate::fish_audio::FishAudioTts<T>,
}
impl<T: crate::fish_audio::FishAudioTransport> FishAudioPcmSynthesizer<T> {
    pub fn new(client: crate::fish_audio::FishAudioTts<T>) -> Self { Self { client } }
}
impl<T: crate::fish_audio::FishAudioTransport> VoiceSynthesizer for FishAudioPcmSynthesizer<T> {
    fn available(&self) -> bool { self.client.is_configured() }
    fn synthesize_pcm16(&mut self, text: &str, _profile: &SenderVoiceProfile) -> Option<Vec<u8>> {
        if !self.client.is_configured() { return None; }
        use std::io::Write;
        use std::process::{Command,Stdio};
        let mp3=self.client.synthesize_mp3(text).ok()?;
        let mut child=Command::new("ffmpeg")
            .args(["-hide_banner","-loglevel","error","-f","mp3","-i","pipe:0","-f","s16le","-acodec","pcm_s16le","-ar","16000","-ac","1","pipe:1"])
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().ok()?;
        child.stdin.take()?.write_all(&mp3).ok()?;
        let output=child.wait_with_output().ok()?;
        if output.status.success() && !output.stdout.is_empty() { Some(output.stdout) } else { None }
    }
}
