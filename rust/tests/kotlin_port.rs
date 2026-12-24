use dyskretny_komunikator::kotlin_compat::*;
#[test]
fn kotlin_call_state_machine_port_matches_all_transitions() {
 let mut c=KotlinCallManager::new("Bakita");
 assert_eq!(c.state,KotlinCallState::Idle);assert!(!c.audio_allowed());
 let id=c.initiate(10.0).unwrap();assert_eq!(id,"call-bakita-1");
 assert_eq!(c.state,KotlinCallState::Ringing);assert!(!c.audio_allowed());
 assert!(c.on_accept(&id));assert!(c.audio_allowed());
 assert_eq!(c.end(),Some(id));assert_eq!(c.state,KotlinCallState::Ended);
 assert_eq!(c.end(),None);
 let invite=c.on_invite("remote-1",20.0);assert_eq!(invite,InviteResult::Ring);
 assert!(c.should_ring());assert_eq!(c.on_invite("remote-1",21.0),InviteResult::Duplicate);
 assert_eq!(c.on_invite("other",21.0),InviteResult::Busy);
 c.toggle_dnd();assert!(!c.should_ring());
 assert_eq!(c.accept().unwrap(),"remote-1");assert!(c.audio_allowed());
 assert!(c.on_remote_end("remote-1"));assert!(!c.audio_allowed());
}
#[test]
fn kotlin_call_timeouts_and_rejects_match() {
 let mut c=KotlinCallManager::new("friend");
 c.initiate(0.0).unwrap();assert!(!c.tick(29.9));assert!(c.tick(30.0));
 assert_eq!(c.state,KotlinCallState::Ended);
 assert_eq!(c.on_invite("x",100.0),InviteResult::Ring);
 assert_eq!(c.reject().unwrap(),"x");assert_eq!(c.state,KotlinCallState::Ended);
}
