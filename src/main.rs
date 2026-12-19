#![forbid(unsafe_code)]
#![allow(dead_code, unused_imports, unused_variables, unused_mut, unused_parens, non_snake_case, non_upper_case_globals)]

//! Differential driver: the same stdin -> stdout protocol as c/driver.c (see the comment there), so the two
//! programs' output can be compared byte-for-byte over a shared corpus. Same buffer sizes as the C driver:
//! 4 MiB source, a compressed buffer sized for it, 8 MiB decompressed output. Every C and D line ends with
//! " h=<16 hex>", the FNV-1a 64 of the whole compressed / decompressed output.

use std::fmt::Write as _;
use std::io::{self, BufRead, Write};

use bzip2_safe_rs::bzlib::{BZ2_bzBuffToBuffCompress, BZ2_bzBuffToBuffDecompress, BZ_OK};

const SRC_CAP: usize = 4 << 20;
const COMP_CAP: usize = SRC_CAP + SRC_CAP / 100 + 600;
const BACK_CAP: usize = 8 << 20;

struct Bufs {
    comp: Vec<u8>,
    back: Vec<u8>,
}

fn main() {
    let stdin = io::stdin();
    let reader = stdin.lock();
    let stdout = io::stdout();
    let mut w = io::BufWriter::new(stdout.lock());
    // allocated once, like the C driver's static buffers
    let mut bufs = Bufs { comp: vec![0u8; COMP_CAP], back: vec![0u8; BACK_CAP] };

    for line in reader.lines() {
        if let Ok(line) = line {
            let mut o = String::new();
            process_line(&line, &mut bufs, &mut o);
            w.write_all(o.as_bytes()).unwrap();
            w.flush().unwrap();
        }
    }
}

fn process_line(line: &str, bufs: &mut Bufs, o: &mut String) {
    let parts: Vec<&str> = line.split(|c: char| c == ' ' || c == '\t' || c == '\r' || c == '\n')
        .filter(|s| !s.is_empty())
        .collect();

    if parts.len() < 4 {
        return;
    }

    let op = parts[0].chars().next().unwrap_or(' ');
    let level: i32 = parts[1].parse().unwrap_or(0);
    let small: i32 = parts[2].parse().unwrap_or(0);
    let hex_str = parts[3];

    let mut src = Vec::new();
    if hex_str != "-" {
        let hex_bytes = hex_str.as_bytes();
        let mut i = 0;
        while i + 1 < hex_bytes.len() && src.len() < SRC_CAP {
            let hi = hexval(hex_bytes[i] as i32);
            let lo = hexval(hex_bytes[i + 1] as i32);
            if hi < 0 || lo < 0 {
                break;
            }
            src.push(((hi << 4) | lo) as u8);
            i += 2;
        }
    }

    if op == 'R' {
        let comp = &mut bufs.comp;
        let mut comp_len = comp.len() as u32;
        let rc = BZ2_bzBuffToBuffCompress(comp, &mut comp_len, &src, src.len() as u32, level, 0, 30);

        write!(o, "C {} {} ", rc, if rc == BZ_OK { comp_len } else { 0 }).unwrap();
        if rc == BZ_OK {
            print_hex(o, &comp[..comp_len as usize], 100000);
            print_fnv(o, &comp[..comp_len as usize]);
        } else {
            o.push('-');
        }
        o.push('\n');

        if rc == BZ_OK {
            let back = &mut bufs.back;
            let mut back_len = back.len() as u32;
            let rc2 = BZ2_bzBuffToBuffDecompress(back, &mut back_len, comp, comp_len, small, 0);

            let status = if rc2 == BZ_OK && (back_len as usize) == src.len() && back[..src.len()] == src[..] {
                "OK"
            } else {
                "MISMATCH"
            };

            writeln!(o, "R {} {} {}", rc2, if rc2 == BZ_OK { back_len } else { 0 }, status).unwrap();
        }
    } else if op == 'D' {
        let back = &mut bufs.back;
        let mut back_len = back.len() as u32;
        let rc = BZ2_bzBuffToBuffDecompress(back, &mut back_len, &src, src.len() as u32, small, 0);

        write!(o, "D {} {} ", rc, if rc == BZ_OK { back_len } else { 0 }).unwrap();
        if rc == BZ_OK {
            print_hex(o, &back[..back_len as usize], 64);
            print_fnv(o, &back[..back_len as usize]);
        } else {
            o.push('-');
        }
        o.push('\n');
    } else if op == 'P' {
        let comp = &mut bufs.comp;
        let mut comp_len = comp.len() as u32;
        let rc = BZ2_bzBuffToBuffCompress(comp, &mut comp_len, &src, src.len() as u32, level, 0, 30);

        writeln!(o, "P {}", rc).unwrap();
    }
}

fn hexval(c: i32) -> i32 {
    if c >= '0' as i32 && c <= '9' as i32 {
        c - '0' as i32
    } else if c >= 'a' as i32 && c <= 'f' as i32 {
        c - 'a' as i32 + 10
    } else if c >= 'A' as i32 && c <= 'F' as i32 {
        c - 'A' as i32 + 10
    } else {
        -1
    }
}

fn print_hex(o: &mut String, p: &[u8], maxbytes: usize) {
    let lim = if p.len() < maxbytes { p.len() } else { maxbytes };
    for b in &p[..lim] {
        write!(o, "{:02x}", b).unwrap();
    }
    if p.len() > maxbytes {
        o.push_str("..");
    }
}

/// " h=<16 hex>": FNV-1a 64 of the whole output, as c/driver.c prints it.
fn print_fnv(o: &mut String, p: &[u8]) {
    let mut h: u64 = 1469598103934665603;
    for &b in p {
        h ^= u64::from(b);
        h = h.wrapping_mul(1099511628211);
    }
    write!(o, " h={:016x}", h).unwrap();
}
