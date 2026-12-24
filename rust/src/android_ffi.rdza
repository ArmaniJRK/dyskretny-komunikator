//! Minimal JNI/C ABI bridge used by the Android Kotlin application.
//! Only deterministic core policy gates cross this boundary. Kotlin remains
//! the UI and keeps a safe Kotlin fallback if the native library is absent.
use std::ffi::c_void;

/// Protocol version as integer 35 (wire string "0.35").
#[no_mangle]
pub extern "system" fn Java_pl_armani_komunikator_RustCore_nativeProtocolVersion(
    _env: *mut c_void, _receiver: *mut c_void,
) -> i32 { 35 }

/// Same friend+enabled gate as AddressBook/User.canConnect in Kotlin.
#[no_mangle]
pub extern "system" fn Java_pl_armani_komunikator_RustCore_nativeCanConnect(
    _env: *mut c_void, _receiver: *mut c_void,
    is_friend: u8, enabled: u8,
) -> u8 { u8::from(is_friend != 0 && enabled != 0) }

/// Audio gate: accepted call AND explicit sender permission are required.
#[no_mangle]
pub extern "system" fn Java_pl_armani_komunikator_RustCore_nativeCanTransmitAudio(
    _env: *mut c_void, _receiver: *mut c_void,
    call_accepted: u8, sender_consent: u8,
) -> u8 { u8::from(call_accepted != 0 && sender_consent != 0) }

#[cfg(test)]
mod tests {
    #[test] fn protocol_is_035() { assert_eq!(super::Java_pl_armani_komunikator_RustCore_nativeProtocolVersion(std::ptr::null_mut(),std::ptr::null_mut()),35); }
    #[test] fn friend_gate_requires_both_flags() {
        let f=super::Java_pl_armani_komunikator_RustCore_nativeCanConnect;
        assert_eq!(f(std::ptr::null_mut(),std::ptr::null_mut(),1,1),1);
        assert_eq!(f(std::ptr::null_mut(),std::ptr::null_mut(),1,0),0);
        assert_eq!(f(std::ptr::null_mut(),std::ptr::null_mut(),0,1),0);
    }
    #[test] fn audio_gate_requires_acceptance_and_consent() {
        let f=super::Java_pl_armani_komunikator_RustCore_nativeCanTransmitAudio;
        assert_eq!(f(std::ptr::null_mut(),std::ptr::null_mut(),1,1),1);
        assert_eq!(f(std::ptr::null_mut(),std::ptr::null_mut(),1,0),0);
    }
}
