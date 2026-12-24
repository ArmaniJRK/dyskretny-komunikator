use dyskretny_komunikator::fish_audio::{FishAudioTransport,FishAudioTts};
struct FakeFish;
impl FishAudioTransport for FakeFish {
    fn synthesize(&self, key:&str, body:&[u8])->Result<Vec<u8>,String> {
        assert_eq!(key,"test-token");
        assert!(body.windows(3).any(|w|w==b"mp3"));
        Ok(b"fake-mp3".to_vec())
    }
}
fn sample_wav()->Vec<u8> {
    let mut wav=vec![0u8;46];
    wav[0..4].copy_from_slice(b"RIFF");
    wav[8..12].copy_from_slice(b"WAVE");
    wav
}
#[test]
fn fish_audio_requires_consent_and_session_sample_and_clears() {
    let mut client=FishAudioTts::new(FakeFish);
    client.configure("test-token",false);
    assert!(client.enroll_wav(sample_wav(),"Cześć",30).is_err());
    client.configure("test-token",true);
    assert!(client.synthesize_mp3("test").is_err());
    client.enroll_wav(sample_wav(),"Cześć",30).unwrap();
    assert!(client.is_configured());
    assert_eq!(client.synthesize_mp3("Odpowiedź Jarvisa").unwrap(),b"fake-mp3");
    client.clear_sample();
    assert!(!client.has_sample());
    assert!(client.synthesize_mp3("test").is_err());
    client.clear();
    assert!(!client.is_configured());
}
#[test]
fn fish_audio_rejects_sample_over_two_minutes() {
    let mut client=FishAudioTts::new(FakeFish);
    client.configure("token",true);
    assert!(client.enroll_wav(sample_wav(),"hello",121).is_err());
}
