//! Kotlin Call.kt -> Rust: state names and transitions are preserved.
#[derive(Debug,Clone,Copy,PartialEq,Eq)]
pub enum KotlinCallState { Idle, Ringing, Incoming, Active, Ended }
impl KotlinCallState {
    pub fn wire_name(self)->&'static str { match self {
        Self::Idle=>"idle",Self::Ringing=>"ringing",Self::Incoming=>"incoming",
        Self::Active=>"active",Self::Ended=>"ended"
    }}
}
#[derive(Debug,Clone,Copy,PartialEq,Eq)]
pub enum InviteResult { Ring, Duplicate, AcceptAgain, Busy }
#[derive(Debug,Clone,PartialEq,Eq)]
pub enum KotlinCallError { WrongState(&'static str), NoIncoming }
pub struct KotlinCallManager {
    pub peer_id:String,pub state:KotlinCallState,pub call_id:Option<String>,
    pub do_not_disturb:bool,pub ring_timeout_seconds:f64,
    deadline:Option<f64>,counter:u64,
}
impl KotlinCallManager {
    pub fn new(peer_id:&str)->Self { Self {
        peer_id:peer_id.to_lowercase(),state:KotlinCallState::Idle,call_id:None,
        do_not_disturb:false,ring_timeout_seconds:30.0,deadline:None,counter:0
    }}
    pub fn audio_allowed(&self)->bool { self.state==KotlinCallState::Active }
    pub fn should_ring(&self)->bool { self.state==KotlinCallState::Incoming && !self.do_not_disturb }
    pub fn toggle_dnd(&mut self)->bool { self.do_not_disturb=!self.do_not_disturb;self.do_not_disturb }
    pub fn initiate(&mut self,now:f64)->Result<String,KotlinCallError> {
        if self.state!=KotlinCallState::Idle && self.state!=KotlinCallState::Ended {
            return Err(KotlinCallError::WrongState(self.state.wire_name()));
        }
        self.counter+=1;let id=format!("call-{}-{}",self.peer_id,self.counter);
        self.call_id=Some(id.clone());self.state=KotlinCallState::Ringing;
        self.deadline=Some(now+self.ring_timeout_seconds);Ok(id)
    }
    pub fn on_invite(&mut self,id:&str,now:f64)->InviteResult {
        if self.state==KotlinCallState::Idle || self.state==KotlinCallState::Ended {
            self.call_id=Some(id.into());self.state=KotlinCallState::Incoming;
            self.deadline=Some(now+self.ring_timeout_seconds);return InviteResult::Ring;
        }
        if self.call_id.as_deref()==Some(id) {
            return if self.state==KotlinCallState::Incoming {InviteResult::Duplicate}
                else {InviteResult::AcceptAgain};
        }
        InviteResult::Busy
    }
    pub fn accept(&mut self)->Result<String,KotlinCallError> {
        if self.state!=KotlinCallState::Incoming{return Err(KotlinCallError::NoIncoming);}
        self.state=KotlinCallState::Active;self.deadline=None;Ok(self.call_id.clone().unwrap_or_default())
    }
    pub fn reject(&mut self)->Result<String,KotlinCallError> {
        if self.state!=KotlinCallState::Incoming{return Err(KotlinCallError::NoIncoming);}
        let id=self.call_id.clone().unwrap_or_default();self.end_internal();Ok(id)
    }
    pub fn on_accept(&mut self,id:&str)->bool {
        if self.state==KotlinCallState::Ringing && self.call_id.as_deref()==Some(id) {
            self.state=KotlinCallState::Active;self.deadline=None;true
        }else{false}
    }
    pub fn on_reject(&mut self,id:&str)->bool {
        if self.state==KotlinCallState::Ringing && self.call_id.as_deref()==Some(id) {
            self.end_internal();true
        }else{false}
    }
    pub fn end(&mut self)->Option<String> {
        if self.state==KotlinCallState::Idle || self.state==KotlinCallState::Ended{return None;}
        let id=self.call_id.clone();self.end_internal();id
    }
    pub fn on_remote_end(&mut self,id:&str)->bool {
        if self.state!=KotlinCallState::Idle && self.state!=KotlinCallState::Ended && self.call_id.as_deref()==Some(id) {
            self.end_internal();true
        }else{false}
    }
    pub fn tick(&mut self,now:f64)->bool {
        if (self.state==KotlinCallState::Ringing || self.state==KotlinCallState::Incoming)
            && self.deadline.is_some_and(|d|now>=d) {self.end_internal();true}else{false}
    }
    fn end_internal(&mut self){self.state=KotlinCallState::Ended;self.call_id=None;self.deadline=None;}
}
