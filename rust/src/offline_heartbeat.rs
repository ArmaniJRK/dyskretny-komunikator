//! Offline Protocol 0.35 heartbeat rules from `offline_heartbeat.py`.
//! Position is ephemeral: no outbox, no retries, one live direct-link attempt.
use std::f64::consts::PI;
pub const PROTOCOL_VERSION:&str="0.35";
pub const HEARTBEAT_TTL_SECONDS:f64=30.0;
#[derive(Debug,Clone,Copy,PartialEq)]
pub struct Position { pub lat:f64, pub lon:f64 }
impl Position {
    pub fn new(lat:f64,lon:f64)->Result<Self,String> {
        if !(-90.0..=90.0).contains(&lat) {return Err(format!("Szerokość geograficzna poza zakresem: {lat}"));}
        if !(-180.0..=180.0).contains(&lon) {return Err(format!("Długość geograficzna poza zakresem: {lon}"));}
        Ok(Self{lat,lon})
    }
}
pub fn distance_m(a:Position,b:Position)->f64 {
    let r=6_371_000.0;let p1=a.lat.to_radians();let p2=b.lat.to_radians();
    let dp=(b.lat-a.lat).to_radians();let dl=(b.lon-a.lon).to_radians();
    let h=(dp/2.0).sin().powi(2)+p1.cos()*p2.cos()*(dl/2.0).sin().powi(2);
    2.0*r*h.sqrt().asin()
}
pub fn bearing_deg(a:Position,b:Position)->f64 {
    let p1=a.lat.to_radians();let p2=b.lat.to_radians();let dl=(b.lon-a.lon).to_radians();
    let y=dl.sin()*p2.cos();let x=p1.cos()*p2.sin()-p1.sin()*p2.cos()*dl.cos();
    (y.atan2(x).to_degrees()+360.0)%360.0
}
pub fn stereo_pan(bearing:f64,heading_deg:f64)->f64 {
    let relative=((bearing-heading_deg+540.0)%360.0-180.0)*PI/180.0;
    relative.sin().clamp(-1.0,1.0)
}
#[derive(Debug,Clone,PartialEq)]
pub struct EphemeralHeartbeat { pub sender_id:String,pub position:Position,pub sent_at:f64,pub protocol:String }
impl EphemeralHeartbeat {
    pub fn new(sender_id:&str,position:Position,sent_at:f64)->Self {
        Self{sender_id:sender_id.to_lowercase(),position,sent_at,protocol:PROTOCOL_VERSION.into()}
    }
    pub fn is_fresh(&self,now:f64,ttl:f64)->bool { let age=now-self.sent_at; age>=0.0 && age<=ttl }
}
#[derive(Debug,Clone,PartialEq,Eq)]
pub enum HeartbeatError { NotFriend, ConsentRequired, LinkUnavailable }
impl std::fmt::Display for HeartbeatError {
    fn fmt(&self,f:&mut std::fmt::Formatter<'_>)->std::fmt::Result {
        f.write_str(match self {Self::NotFriend=>"Heartbeat tylko do aktywnego znajomego.",Self::ConsentRequired=>"Brak zgody na udostępnienie lokalizacji.",Self::LinkUnavailable=>"Brak żywego łącza: heartbeat nie wysłany i nie czeka w kolejce."})
    }
}
impl std::error::Error for HeartbeatError {}
pub trait DirectLink { fn live(&self)->bool; fn send_once(&mut self,payload:&EphemeralHeartbeat)->Result<(),String>; fn attempts(&self)->u64; }
pub struct CallbackDirectLink<F:FnMut(&EphemeralHeartbeat)->Result<(),String>> { sender:Option<F>,attempts:u64,pub kind:String }
impl<F:FnMut(&EphemeralHeartbeat)->Result<(),String>> CallbackDirectLink<F> {
    pub fn new(kind:&str,sender:Option<F>)->Self {Self{sender,attempts:0,kind:kind.into()}}
}
impl<F:FnMut(&EphemeralHeartbeat)->Result<(),String>> DirectLink for CallbackDirectLink<F> {
    fn live(&self)->bool {self.sender.is_some()}
    fn attempts(&self)->u64 {self.attempts}
    fn send_once(&mut self,payload:&EphemeralHeartbeat)->Result<(),String> {
        self.attempts+=1;
        match self.sender.as_mut(){Some(send)=>send(payload),None=>Err(format!("Brak żywego łącza {}: heartbeat nie wysłany i nie czeka w kolejce.",self.kind))}
    }
}
/// Check consent and friend status before exactly one attempt. A failed
/// link is never queued or retried.
pub fn send_heartbeat_once<F>(
    book:&crate::address_book::AddressBook,peer_id:&str,position:Position,link:&mut dyn DirectLink,
    consent:bool,now:f64,
)->Result<EphemeralHeartbeat,HeartbeatError>
where F:FnMut(&EphemeralHeartbeat)->Result<(),String> {
    if !consent {return Err(HeartbeatError::ConsentRequired);}
    let peer=book.users.get(&peer_id.to_lowercase()).ok_or(HeartbeatError::NotFriend)?;
    if !peer.can_connect() {return Err(HeartbeatError::NotFriend);}
    let beat=EphemeralHeartbeat::new(&book.self_user.id,position,now);
    if !link.live(){return Err(HeartbeatError::LinkUnavailable);}
    link.send_once(&beat).map_err(|_|HeartbeatError::LinkUnavailable)?;
    Ok(beat)
}
