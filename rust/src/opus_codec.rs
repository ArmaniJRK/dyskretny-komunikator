//! Reguły kodeka z `opus_codec.py`: ramka PCM16 mono 16 kHz / 20 ms.
//! Gdy backend Opus nie jest dostępny lub zawiedzie, zachowujemy
//! zgodność protokołu przez payload PCM z jednobajtowym prefiksem.
pub const SAMPLE_RATE: u32 = 16_000;
pub const FRAME_SAMPLES: usize = 320;
pub const PCM_FRAME_BYTES: usize = FRAME_SAMPLES * 2;
pub const OPUS_BITRATE: u32 = 24_000;
pub const CODEC_PCM: u8 = 0;
pub const CODEC_OPUS: u8 = 1;

pub trait OpusBackend: Send {
    fn encode(&mut self, pcm: &[u8], samples: usize) -> Result<Vec<u8>, String>;
    fn decode(&mut self, packet: &[u8], samples: usize) -> Result<Vec<u8>, String>;
}

pub struct OpusCodec {
    backend: Option<Box<dyn OpusBackend>>,
}
impl OpusCodec {
    pub fn new(backend: Option<Box<dyn OpusBackend>>) -> Self { Self { backend } }
    pub fn available(&self) -> bool { self.backend.is_some() }

    /// Prefix 1 = Opus, 0 = raw PCM. Non-20ms input always uses PCM.
    pub fn encode(&mut self, pcm: &[u8]) -> Vec<u8> {
        if pcm.len() == PCM_FRAME_BYTES {
            if let Some(codec) = self.backend.as_mut() {
                if let Ok(encoded) = codec.encode(pcm, FRAME_SAMPLES) {
                    let mut out = Vec::with_capacity(encoded.len() + 1);
                    out.push(CODEC_OPUS);
                    out.extend_from_slice(&encoded);
                    return out;
                }
            }
        }
        let mut out = Vec::with_capacity(pcm.len() + 1);
        out.push(CODEC_PCM);
        out.extend_from_slice(pcm);
        out
    }

    /// Legacy payloads without a prefix are treated as PCM.
    pub fn decode(&mut self, payload: &[u8]) -> Vec<u8> {
        if payload.is_empty() { return Vec::new(); }
        let (codec, data) = (payload[0], &payload[1..]);
        match codec {
            CODEC_OPUS => match self.backend.as_mut() {
                Some(backend) => backend.decode(data, FRAME_SAMPLES)
                    .unwrap_or_else(|_| vec![0; PCM_FRAME_BYTES]),
                None => data.to_vec(),
            },
            CODEC_PCM => data.to_vec(),
            _ => payload.to_vec(),
        }
    }
}
