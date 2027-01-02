//! A small library with code for each system.

/// The number of characters in a name.
pub fn length(name: &str) -> usize {
    name.chars().filter(|c| *c != '\0').count()
}

/// The number of UTF-16 units in a name.
#[cfg(windows)]
pub fn units(name: &std::ffi::OsStr) -> usize {
    use std::os::windows::ffi::OsStrExt;
    name.encode_wide().count()
}
