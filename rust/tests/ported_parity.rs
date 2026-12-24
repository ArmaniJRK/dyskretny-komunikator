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

use dyskretny_komunikator::address_book::{AddressBook,Relation,User};
use dyskretny_komunikator::offline_heartbeat::*;
#[test]
fn offline_heartbeat_is_ephemeral_consent_gated_and_never_queued() {
    let me=User::new("me","Me",Relation::SelfUser);
    let mut book=AddressBook::new(me);
    book.add_user(User::new("friend","Friend",Relation::Friend)).unwrap();
    let pos=Position::new(51.5,-0.1).unwrap();
    let mut sent=0;
    let mut link=CallbackDirectLink::new("wifi-direct",Some(|_:&EphemeralHeartbeat| {sent+=1;Ok(())}));
    assert_eq!(send_heartbeat_once(&book,"friend",pos,&mut link,false,100.0),Err(HeartbeatError::ConsentRequired));
    assert_eq!(link.attempts(),0);
    let beat=send_heartbeat_once(&book,"friend",pos,&mut link,true,100.0).unwrap();
    assert_eq!(beat.protocol,"0.35");
    assert!(beat.is_fresh(110.0,HEARTBEAT_TTL_SECONDS));
    assert!(!beat.is_fresh(131.0,HEARTBEAT_TTL_SECONDS));
    drop(link);
    assert_eq!(sent,1);
    let mut no_link=CallbackDirectLink::new("bluetooth-le",None::<fn(&EphemeralHeartbeat)->Result<(),String>>);
    assert_eq!(send_heartbeat_once(&book,"friend",pos,&mut no_link,true,100.0),Err(HeartbeatError::LinkUnavailable));
    assert_eq!(no_link.attempts(),0);
}
#[test]
fn offline_heartbeat_geometry_matches_haversine_and_bearing_rules() {
    let a=Position::new(0.0,0.0).unwrap();
    let b=Position::new(0.0,1.0).unwrap();
    assert!((distance_m(a,b)-111_194.9).abs()<2.0);
    assert!((bearing_deg(a,b)-90.0).abs()<0.001);
    assert!((stereo_pan(90.0,0.0)-1.0).abs()<0.001);
    assert!(Position::new(91.0,0.0).is_err());
}
