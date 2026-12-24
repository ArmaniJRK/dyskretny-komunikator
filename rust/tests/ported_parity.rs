use dyskretny_komunikator::opus_codec::*;
use dyskretny_komunikator::sat_telephony::*;
use dyskretny_komunikator::speech_commands::*;
use dyskretny_komunikator::tor_transport::*;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::thread;
use std::time::Duration;

struct FakeOpus;
impl OpusBackend for FakeOpus {
    fn encode(&mut self, pcm: &[u8], _: usize) -> Result<Vec<u8>, String> { Ok(vec![0xaa, pcm[0]]) }
    fn decode(&mut self, packet: &[u8], _: usize) -> Result<Vec<u8>, String> { Ok(vec![packet[0]; PCM_FRAME_BYTES]) }
}
#[test]
fn opus_python_fallback_prefix_and_backend_rules_match() {
    let mut pcm_codec=OpusCodec::new(None);
    let pcm=vec![7; PCM_FRAME_BYTES];
    let encoded=pcm_codec.encode(&pcm);
    assert_eq!(encoded[0], CODEC_PCM);
    assert_eq!(pcm_codec.decode(&encoded), pcm);
    assert_eq!(pcm_codec.decode(&[99,1,2]), vec![99,1,2]);
    let mut opus=OpusCodec::new(Some(Box::new(FakeOpus)));
    let encoded=opus.encode(&pcm);
    assert_eq!(encoded, vec![CODEC_OPUS,0xaa,7]);
    assert_eq!(opus.decode(&encoded), vec![0xaa;PCM_FRAME_BYTES]);
    assert_eq!(opus.encode(&[1,2])[0], CODEC_PCM);
}
struct FakeAsr;
impl AsrBackend for FakeAsr {
    fn feed(&mut self, _: &[u8]) -> Result<Option<String>,String> { Ok(Some("  zadzwon bakita  ".into())) }
}
#[test]
fn speech_commands_require_parse_and_verified_speaker_before_execution() {
    let mut asr=SpeechCommandRecognizer::new(Some(Box::new(FakeAsr)));
    assert!(asr.available());
    assert_eq!(asr.feed(&[0]),Some("zadzwon bakita".into()));
    let mut executed=false;
    let rejected=dispatch_spoken_command("zadzwon bakita", |_| Some("call"), |_| executed=true, Some(&||false), |c| c.to_string());
    assert!(rejected.starts_with("odrzucono"));
    assert!(!executed);
    let accepted=dispatch_spoken_command("zadzwon bakita", |_| Some("call"), |_| executed=true, Some(&||true), |c| c.to_string());
    assert_eq!(accepted,"wykonano komendę: call");
    assert!(executed);
}
#[test]
fn satellite_network_and_identifiers_match_python_rules() {
    assert_eq!(detect_satellite_network("+881612345678"),Some("iridium"));
    assert_eq!(detect_satellite_network("+870123456789"),Some("inmarsat"));
    assert_eq!(detect_satellite_network("+882161234567"),Some("thuraya"));
    assert_eq!(normalize_satellite_id("esn","a1-b2-c3-d4").unwrap(),"esn:A1B2C3D4");
    assert_eq!(normalize_satellite_id("meid","a1000012345678").unwrap(),"meid:A1000012345678");
    assert_eq!(normalize_satellite_id("satphone","881812345678").unwrap(),"satphone:+881812345678");
    assert!(normalize_satellite_id("iridium","+881812345678").is_err());
    assert_eq!(typical_latency_ms("geo-unknown"),None);
    assert_eq!(typical_latency_ms("inmarsat"),Some(500));
    assert_eq!(typical_latency_ms("iridium"),Some(50));
}
#[test]
fn tor_packet_framing_round_trips_over_tcp() {
    let listener=TcpListener::bind("127.0.0.1:0").unwrap();
    let addr=listener.local_addr().unwrap();
    let server=thread::spawn(move || {
        let (mut stream,_)=listener.accept().unwrap();
        assert_eq!(recv_packet(&mut stream).unwrap(),Some(b"hello".to_vec()));
        send_packet(&mut stream,b"world").unwrap();
    });
    let mut client=TcpStream::connect_timeout(&addr,Duration::from_secs(2)).unwrap();
    send_packet(&mut client,b"hello").unwrap();
    assert_eq!(recv_packet(&mut client).unwrap(),Some(b"world".to_vec()));
    server.join().unwrap();
}
