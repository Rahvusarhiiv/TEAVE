//! Small, import-free ABI for the single-threaded browser worker.
//!
//! The host fills the input buffer before calling extract. Both buffers
//! belong to this module; their pointers are valid until the next call that
//! clears or resizes them. Python and Rust offsets are Unicode code points.

use std::cell::RefCell;

thread_local! {
    static INPUT: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
    static OUTPUT: RefCell<Vec<u32>> = const { RefCell::new(Vec::new()) };
}

#[no_mangle]
pub extern "C" fn teave_abi_version() -> u32 {
    1
}

#[no_mangle]
pub extern "C" fn teave_input(len: usize) -> *mut u8 {
    INPUT.with(|input| {
        let mut input = input.borrow_mut();
        input.resize(len, 0);
        input.as_mut_ptr()
    })
}

#[no_mangle]
pub extern "C" fn teave_extract(mode: u32) -> i32 {
    INPUT.with(|input| {
        OUTPUT.with(|output| {
            let mut input = input.borrow_mut();
            let mut output = output.borrow_mut();
            output.clear();
            let result = if let Ok(text) = std::str::from_utf8(&input) {
                match mode {
                    0 => output.extend(super::ascii_digit_starts(text).map(|p| p as u32)),
                    1 => {
                        for (start, end, kind, validation) in super::scan(text) {
                            let kind = match kind {
                                "EMAIL_ADDRESS" => 0,
                                "URL" => 1,
                                "IP_ADDRESS" => 2,
                                "EE_PERSONAL_CODE" => 3,
                                "FI_PERSONAL_CODE" => 4,
                                "CREDIT_CARD" => 5,
                                "IBAN_CODE" => 6,
                                _ => unreachable!("unknown PII kind"),
                            };
                            let validation = match validation {
                                "syntax" => 0,
                                "checksum-and-calendar" => 1,
                                "checksum" => 2,
                                _ => unreachable!("unknown PII validation"),
                            };
                            output.extend([start as u32, end as u32, kind, validation]);
                        }
                    }
                    _ => {
                        input.fill(0);
                        return -1;
                    }
                }
                output.len() as i32
            } else {
                -1
            };
            input.fill(0);
            result
        })
    })
}

#[no_mangle]
pub extern "C" fn teave_output() -> *const u32 {
    OUTPUT.with(|output| output.borrow().as_ptr())
}
