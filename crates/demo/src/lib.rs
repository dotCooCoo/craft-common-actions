//! A small library with code for each system.

/// The number of characters in a name.
pub fn length(name: &str) -> usize {
    name.chars().count()
}

/// The number of UTF-16 units in a name.
#[cfg(windows)]
pub fn units(name: &std::ffi::OsStr) -> usize {
    use std::os::windows::ffi::OsStrExt;
    name.encode_wide().filter(|unit| *unit != 0).count()
}
