//! Ramkowanie i SOCKS5 transportu Tor z `tor_transport.py`.
//! SOCKS5 działa przez lokalny proxy (domyślnie 127.0.0.1:9050).
use std::io::{self, Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::time::Duration;
pub const TOR_SOCKS_HOST: &str = "127.0.0.1";
pub const TOR_SOCKS_PORT: u16 = 9050;
pub const MAX_PACKET_BYTES: usize = 16 * 1024 * 1024;

pub fn socks5_connect(proxy_host:&str, proxy_port:u16, dest_host:&str, dest_port:u16, timeout:Duration) -> io::Result<TcpStream> {
    let proxy=(proxy_host,proxy_port).to_socket_addrs()?.next().ok_or_else(|| io::Error::new(io::ErrorKind::NotFound,"Nie znaleziono proxy SOCKS5"))?;
    let mut stream=TcpStream::connect_timeout(&proxy,timeout)?;
    stream.set_read_timeout(Some(timeout))?;
    stream.set_write_timeout(Some(timeout))?;
    stream.write_all(&[0x05,0x01,0x00])?;
    let mut greeting=[0u8;2]; stream.read_exact(&mut greeting)?;
    if greeting != [0x05,0x00] { return Err(io::Error::new(io::ErrorKind::PermissionDenied,"Proxy SOCKS5 odrzuciło połączenie (czy Tor działa na 127.0.0.1:9050?).")); }
    let host=dest_host.as_bytes();
    if host.is_empty() || host.len()>255 { return Err(io::Error::new(io::ErrorKind::InvalidInput,"Nieprawidłowa długość hosta SOCKS5")); }
    let mut request=Vec::with_capacity(host.len()+7);
    request.extend_from_slice(&[0x05,0x01,0x00,0x03,host.len() as u8]);
    request.extend_from_slice(host); request.extend_from_slice(&dest_port.to_be_bytes());
    stream.write_all(&request)?;
    let mut header=[0u8;4]; stream.read_exact(&mut header)?;
    if header[0]!=0x05 || header[1]!=0x00 { return Err(io::Error::new(io::ErrorKind::ConnectionRefused,format!("Tor nie połączył z {dest_host}:{dest_port} (kod SOCKS5: {})",header[1]))); }
    let tail=match header[3] { 0x01=>6, 0x04=>18, 0x03=>{let mut n=[0];stream.read_exact(&mut n)?;n[0] as usize+2}, _=>return Err(io::Error::new(io::ErrorKind::InvalidData,"Nieznany typ adresu SOCKS5")) };
    let mut discard=vec![0;tail]; stream.read_exact(&mut discard)?;
    Ok(stream)
}
pub fn send_packet(stream:&mut TcpStream, packet:&[u8])->io::Result<()> {
    if packet.len()>MAX_PACKET_BYTES { return Err(io::Error::new(io::ErrorKind::InvalidInput,"Pakiet przekracza limit 16 MiB")); }
    stream.write_all(&(packet.len() as u32).to_be_bytes())?; stream.write_all(packet)
}
/// Returns None only when the stream is cleanly closed before a new header.
pub fn recv_packet(stream:&mut TcpStream)->io::Result<Option<Vec<u8>>> {
    let mut first=[0u8;1];
    match stream.read(&mut first)? { 0=>return Ok(None), _=>{} }
    let mut rest=[0u8;3]; stream.read_exact(&mut rest)?;
    let len=u32::from_be_bytes([first[0],rest[0],rest[1],rest[2]]) as usize;
    if len>MAX_PACKET_BYTES { return Err(io::Error::new(io::ErrorKind::InvalidData,"Ramka przekracza limit 16 MiB")); }
    let mut data=vec![0;len]; stream.read_exact(&mut data)?; Ok(Some(data))
}
