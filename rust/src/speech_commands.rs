//! Reguły ASR z `speech_commands.py`. Silnik ASR jest adapterem
//! (np. Vosk); brak backendu oznacza brak rozpoznawania, nie awarię app.
pub trait AsrBackend: Send {
    /// Feed PCM16 16 kHz mono; return final utterance, if any.
    fn feed(&mut self, pcm: &[u8]) -> Result<Option<String>, String>;
}
pub struct SpeechCommandRecognizer {
    backend: Option<Box<dyn AsrBackend>>,
}
impl SpeechCommandRecognizer {
    pub fn new(backend: Option<Box<dyn AsrBackend>>) -> Self { Self { backend } }
    pub fn available(&self) -> bool { self.backend.is_some() }
    pub fn feed(&mut self, pcm: &[u8]) -> Option<String> {
        self.backend.as_mut()?.feed(pcm).ok().flatten()
            .map(|s| s.trim().to_owned()).filter(|s| !s.is_empty())
    }
}

/// Parse recognized text through the same command parser as typed input.
/// Speaker verification runs before execute; an unverified speaker never
/// causes a command side effect.
pub fn dispatch_spoken_command<C>(
    text: &str,
    parse: impl FnOnce(&str) -> Option<C>,
    execute: impl FnOnce(C),
    verify_speaker: Option<&dyn Fn() -> bool>,
    command_name: impl FnOnce(&C) -> String,
) -> String {
    let Some(command) = parse(text) else {
        return format!("nie rozpoznano komendy: {text:?}");
    };
    if verify_speaker.is_some_and(|verify| !verify()) {
        return "odrzucono: głos niezgodny z profilem właściciela".into();
    }
    let name = command_name(&command);
    execute(command);
    format!("wykonano komendę: {name}")
}
