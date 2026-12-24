//! Session-only Fish Audio voice cloning rules from `voice_clone.py`.
//! The caller owns microphone capture and supplies a WAV sample. This
//! module never persists the sample or API key. Network access is injected;
//! CurlFishAudioTransport is an optional adapter when curl + sh are present.
use std::io::Write;
use std::process::{Command, Stdio};

pub const API_ENDPOINT: &str = "https://api.fish.audio/v1/tts";
pub const MODEL: &str = "s3-pro-free";
pub const MAX_SAMPLE_SECONDS: u32 = 120;

pub trait FishAudioTransport: Send + Sync {
    fn synthesize(&self, api_key: &str, msgpack_body: &[u8]) -> Result<Vec<u8>, String>;
}

/// HTTP adapter using the system curl executable; API key is passed as an
/// environment variable (not in command-line arguments), request body on stdin.
pub struct CurlFishAudioTransport;
impl FishAudioTransport for CurlFishAudioTransport {
    fn synthesize(&self, api_key: &str, body: &[u8]) -> Result<Vec<u8>, String> {
        if api_key.trim().is_empty() { return Err("Brak klucza API Fish Audio.".into()); }
        let script = "exec curl --fail --silent --show-error --connect-timeout 15 --max-time 120 --request POST --header \"Authorization: Bearer $FISH_AUDIO_API_KEY\" --header 'Content-Type: application/msgpack' --header 'model: s3-pro-free' --data-binary @- https://api.fish.audio/v1/tts";
        let mut child = Command::new("sh").arg("-c").arg(script)
            .env("FISH_AUDIO_API_KEY", api_key)
            .stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped())
            .spawn().map_err(|e| format!("Nie można uruchomić curl: {e}"))?;
        child.stdin.take().ok_or("Brak stdin curl")?.write_all(body)
            .map_err(|e| format!("Błąd wysyłania żądania Fish Audio: {e}"))?;
        let output = child.wait_with_output().map_err(|e| format!("Błąd curl: {e}"))?;
        if !output.status.success() {
            let reason=String::from_utf8_lossy(&output.stderr);
            return Err(format!("Fish Audio/curl: {}", reason.trim()));
        }
        if output.stdout.is_empty() { return Err("Fish Audio zwróciło pusty plik audio.".into()); }
        Ok(output.stdout)
    }
}

pub struct FishAudioTts<T: FishAudioTransport> {
    transport: T,
    api_key: String,
    consent: bool,
    sample_wav: Option<Vec<u8>>,
    sample_transcript: String,
}
impl<T: FishAudioTransport> FishAudioTts<T> {
    pub fn new(transport:T)->Self { Self { transport, api_key:String::new(), consent:false, sample_wav:None, sample_transcript:String::new() } }
    /// Configure only for this process/session. Revoking consent clears sample.
    pub fn configure(&mut self, api_key:&str, consent:bool) {
        self.api_key=api_key.trim().to_owned(); self.consent=consent;
        if !consent { self.clear_sample(); }
    }
    pub fn enroll_wav(&mut self, wav:Vec<u8>, transcript:&str, duration_seconds:u32)->Result<(),String> {
        if !self.consent { return Err("Wymagana zgoda na wysłanie próbki do Fish Audio.".into()); }
        if duration_seconds==0 || duration_seconds>MAX_SAMPLE_SECONDS { return Err("Próbka musi mieć od 1 do 120 sekund.".into()); }
        if wav.len()<44 || &wav[0..4]!=b"RIFF" || &wav[8..12]!=b"WAVE" { return Err("Próbka musi być poprawnym plikiem WAV.".into()); }
        if transcript.trim().is_empty() { return Err("Brak transkrypcji próbki głosu.".into()); }
        self.sample_wav=Some(wav); self.sample_transcript=transcript.trim().to_owned(); Ok(())
    }
    pub fn has_sample(&self)->bool { self.sample_wav.is_some() }
    pub fn is_configured(&self)->bool { self.consent && !self.api_key.is_empty() && self.has_sample() }
    pub fn clear_sample(&mut self) { self.sample_wav=None; self.sample_transcript.clear(); }
    pub fn clear(&mut self) { self.clear_sample(); self.api_key.clear(); self.consent=false; }
    pub fn synthesize_mp3(&self, text:&str)->Result<Vec<u8>,String> {
        if !self.consent { return Err("Brak zgody na wysłanie próbki do Fish Audio.".into()); }
        if self.api_key.is_empty() { return Err("Brak klucza API Fish Audio.".into()); }
        let wav=self.sample_wav.as_ref().ok_or("Najpierw nagraj próbkę głosu.")?;
        let body=msgpack_request(text,wav,&self.sample_transcript);
        self.transport.synthesize(&self.api_key,&body)
    }
}
fn mp_str(s:&str)->Vec<u8> {
    let b=s.as_bytes(); let mut out=Vec::new();
    if b.len()<32 { out.push(0xa0|b.len() as u8); }
    else if b.len()<256 { out.extend_from_slice(&[0xd9,b.len() as u8]); }
    else { out.extend_from_slice(&[0xda,(b.len()>>8) as u8,b.len() as u8]); }
    out.extend_from_slice(b); out
}
fn mp_int(n:u8)->Vec<u8> { if n<128 {vec![n]} else {vec![0xcc,n]} }
fn mp_bin(b:&[u8])->Vec<u8> {
    let mut out=Vec::new();
    if b.len()<256 {out.extend_from_slice(&[0xc4,b.len() as u8]);}
    else if b.len()<65536 {out.extend_from_slice(&[0xc5,(b.len()>>8) as u8,b.len() as u8]);}
    else {out.extend_from_slice(&[0xc6,(b.len()>>24) as u8,(b.len()>>16) as u8,(b.len()>>8) as u8,b.len() as u8]);}
    out.extend_from_slice(b);out
}
fn mp_map(items:Vec<(&str,Vec<u8>)>)->Vec<u8> {
    let mut out=vec![0x80|items.len() as u8];
    for (k,v) in items {out.extend(mp_str(k));out.extend(v);} out
}
fn msgpack_request(text:&str,wav:&[u8],transcript:&str)->Vec<u8> {
    let reference=mp_map(vec![("audio",mp_bin(wav)),("text",mp_str(transcript))]);
    let mut refs=vec![0x91];refs.extend(reference);
    mp_map(vec![
        ("text",mp_str(&text.chars().take(3000).collect::<String>())),
        ("format",mp_str("mp3")),
        ("mp3_bitrate",mp_int(128)),
        ("references",refs),
    ])
}
