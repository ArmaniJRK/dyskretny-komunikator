//! Kanały dostarczenia głosu po stronie odbiorcy: V2K albo
//! słuchawki/głośnik. Odpowiednik voice_delivery.py.
//!
//! Uczciwie: kod nie zawiera prawdziwego nadajnika V2K. Kanał
//! `v2k` to interfejs pod przyszły zewnętrzny backend; bez niego
//! router wraca na słuchawki. Odbiorca może kanał wyłączyć
//! w każdej chwili — wyłączony kanał blokuje dostarczenie.

use std::fmt;

pub const CHANNEL_HEADPHONES: &str = "headphones";
pub const CHANNEL_V2K: &str = "v2k";

pub fn normalize_channel_name(name: &str) -> Result<&'static str, String> {
    match name.trim().to_lowercase().as_str() {
        "headphones" | "sluchawki" | "słuchawki" | "glosnik"
        | "głośnik" | "speaker" => Ok(CHANNEL_HEADPHONES),
        "v2k" => Ok(CHANNEL_V2K),
        other => Err(format!(
            "Nieznany kanał głosu: {other:?} (dostępne: sluchawki, v2k)."
        )),
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DeliveryResult {
    pub status: &'static str, // delivered / blocked / fallback
    pub channel: &'static str,
    pub reason: Option<String>,
}

impl DeliveryResult {
    fn blocked(channel: &'static str, reason: String) -> Self {
        DeliveryResult {
            status: "blocked",
            channel,
            reason: Some(reason),
        }
    }
}

impl fmt::Display for DeliveryResult {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} przez {}", self.status, self.channel)?;
        if let Some(reason) = &self.reason {
            write!(f, " ({reason})")?;
        }
        Ok(())
    }
}

/// Kanał dostarczenia głosu do odbiorcy (ramki PCM16).
pub trait VoiceDeliveryChannel {
    fn name(&self) -> &'static str;
    fn available(&self) -> bool;
    fn enabled(&self) -> bool;
    /// Przełącznik odbiorcy: wyłączenie/wyciszenie w każdej chwili.
    fn set_enabled(&mut self, enabled: bool);
    fn deliver_pcm(
        &mut self,
        pcm: &[u8],
        sender_id: &str,
        can_connect: bool,
        audio_allowed: bool,
    ) -> Result<DeliveryResult, String>;
}

/// Wspólna bramka reguł: znajomy, akceptacja, przełącznik.
fn gate(
    channel: &'static str,
    enabled: bool,
    sender_id: &str,
    can_connect: bool,
    audio_allowed: bool,
) -> Option<DeliveryResult> {
    if !enabled {
        return Some(DeliveryResult::blocked(
            channel,
            "kanał wyłączony/wyciszony przez odbiorcę".to_string(),
        ));
    }
    if !can_connect {
        return Some(DeliveryResult::blocked(
            channel,
            format!(
                "{sender_id} nie jest aktywnym znajomym z książki adresowej"
            ),
        ));
    }
    if !audio_allowed {
        return Some(DeliveryResult::blocked(
            channel,
            "brak akceptacji połączenia przez odbiorcę".to_string(),
        ));
    }
    None
}

/// Słuchawki/głośnik: działający kanał odtwarzania audio.
pub struct HeadphoneChannel {
    sink: Option<Box<dyn FnMut(&[u8])>>,
    enabled: bool,
    pub frames_delivered: usize,
}

impl HeadphoneChannel {
    pub fn new(sink: Option<Box<dyn FnMut(&[u8])>>) -> Self {
        HeadphoneChannel {
            sink,
            enabled: true,
            frames_delivered: 0,
        }
    }
}

impl VoiceDeliveryChannel for HeadphoneChannel {
    fn name(&self) -> &'static str {
        CHANNEL_HEADPHONES
    }
    fn available(&self) -> bool {
        true
    }
    fn enabled(&self) -> bool {
        self.enabled
    }
    fn set_enabled(&mut self, enabled: bool) {
        self.enabled = enabled;
    }
    fn deliver_pcm(
        &mut self,
        pcm: &[u8],
        sender_id: &str,
        can_connect: bool,
        audio_allowed: bool,
    ) -> Result<DeliveryResult, String> {
        if let Some(blocked) = gate(
            self.name(),
            self.enabled,
            sender_id,
            can_connect,
            audio_allowed,
        ) {
            return Ok(blocked);
        }
        if let Some(sink) = &mut self.sink {
            sink(pcm);
        }
        self.frames_delivered += 1;
        Ok(DeliveryResult {
            status: "delivered",
            channel: self.name(),
            reason: None,
        })
    }
}

/// Interfejs kanału V2K / podobnie działającego systemu.
/// Bez podłączonego backendu kanał jest niedostępny.
pub struct V2KChannel {
    backend: Option<Box<dyn FnMut(&[u8]) -> Result<(), String>>>,
    enabled: bool,
    pub frames_delivered: usize,
}

impl V2KChannel {
    pub fn new(
        backend: Option<Box<dyn FnMut(&[u8]) -> Result<(), String>>>,
    ) -> Self {
        V2KChannel {
            backend,
            enabled: true,
            frames_delivered: 0,
        }
    }
}

impl VoiceDeliveryChannel for V2KChannel {
    fn name(&self) -> &'static str {
        CHANNEL_V2K
    }
    fn available(&self) -> bool {
        self.backend.is_some()
    }
    fn enabled(&self) -> bool {
        self.enabled
    }
    fn set_enabled(&mut self, enabled: bool) {
        self.enabled = enabled;
    }
    fn deliver_pcm(
        &mut self,
        pcm: &[u8],
        sender_id: &str,
        can_connect: bool,
        audio_allowed: bool,
    ) -> Result<DeliveryResult, String> {
        if let Some(blocked) = gate(
            self.name(),
            self.enabled,
            sender_id,
            can_connect,
            audio_allowed,
        ) {
            return Ok(blocked);
        }
        match &mut self.backend {
            None => Err(
                "brak podłączonego backendu V2K (prototyp nie zawiera \
                 nadajnika V2K)"
                    .to_string(),
            ),
            Some(backend) => {
                backend(pcm)?;
                self.frames_delivered += 1;
                Ok(DeliveryResult {
                    status: "delivered",
                    channel: self.name(),
                    reason: None,
                })
            }
        }
    }
}

/// Wybór kanału odbiorcy z fallbackiem na słuchawki.
/// Wyłączony kanał blokuje bez fallbacku — wyciszenie to cisza.
pub struct VoiceDeliveryRouter {
    pub headphones: HeadphoneChannel,
    pub v2k: V2KChannel,
    pub preferred: &'static str,
}

impl VoiceDeliveryRouter {
    pub fn new(
        headphones: HeadphoneChannel,
        v2k: V2KChannel,
        preferred: &str,
    ) -> Result<Self, String> {
        Ok(VoiceDeliveryRouter {
            headphones,
            v2k,
            preferred: normalize_channel_name(preferred)?,
        })
    }

    pub fn select(&mut self, name: &str) -> Result<&'static str, String> {
        self.preferred = normalize_channel_name(name)?;
        Ok(self.preferred)
    }

    pub fn set_enabled(
        &mut self,
        name: &str,
        enabled: bool,
    ) -> Result<(), String> {
        match normalize_channel_name(name)? {
            CHANNEL_V2K => self.v2k.set_enabled(enabled),
            _ => self.headphones.set_enabled(enabled),
        }
        Ok(())
    }

    pub fn preferred_enabled(&self) -> bool {
        match self.preferred {
            CHANNEL_V2K => self.v2k.enabled(),
            _ => self.headphones.enabled(),
        }
    }

    pub fn preferred_available(&self) -> bool {
        match self.preferred {
            CHANNEL_V2K => self.v2k.available(),
            _ => self.headphones.available(),
        }
    }

    pub fn deliver_pcm(
        &mut self,
        pcm: &[u8],
        sender_id: &str,
        can_connect: bool,
        audio_allowed: bool,
    ) -> DeliveryResult {
        let result = match self.preferred {
            CHANNEL_V2K => self
                .v2k
                .deliver_pcm(pcm, sender_id, can_connect, audio_allowed),
            _ => self.headphones.deliver_pcm(
                pcm,
                sender_id,
                can_connect,
                audio_allowed,
            ),
        };
        match result {
            Ok(delivery) => delivery,
            Err(error) => {
                if self.preferred == CHANNEL_HEADPHONES {
                    return DeliveryResult::blocked(
                        CHANNEL_HEADPHONES,
                        error,
                    );
                }
                match self.headphones.deliver_pcm(
                    pcm,
                    sender_id,
                    can_connect,
                    audio_allowed,
                ) {
                    Ok(fallback) if fallback.status == "delivered" => {
                        DeliveryResult {
                            status: "fallback",
                            channel: CHANNEL_HEADPHONES,
                            reason: Some(format!(
                                "kanał {} niedostępny ({error}); użyto \
                                 słuchawek/głośnika",
                                self.preferred
                            )),
                        }
                    }
                    Ok(fallback) => fallback,
                    Err(error) => {
                        DeliveryResult::blocked(CHANNEL_HEADPHONES, error)
                    }
                }
            }
        }
    }
}
