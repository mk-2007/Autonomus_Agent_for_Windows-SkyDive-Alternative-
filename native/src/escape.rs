use std::io::{self, Read, Write};
use windows::Win32::{
    Foundation::{LPARAM, LRESULT, WPARAM},
    System::LibraryLoader::GetModuleHandleW,
    UI::{
        Input::KeyboardAndMouse::{GetAsyncKeyState, VK_ESCAPE},
        WindowsAndMessaging::{
            CallNextHookEx, GetMessageW, PostQuitMessage, SetWindowsHookExW, UnhookWindowsHookEx,
            HC_ACTION, KBDLLHOOKSTRUCT, MSG, WH_KEYBOARD_LL, WM_KEYDOWN, WM_SYSKEYDOWN,
        },
    },
};

const ESC_EXIT: i32 = 27;

unsafe extern "system" fn keyboard_hook(code: i32, message: WPARAM, data: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 && matches!(message.0 as u32, WM_KEYDOWN | WM_SYSKEYDOWN) {
        // Windows supplies this structure for the duration of an HC_ACTION callback.
        let key = &*(data.0 as *const KBDLLHOOKSTRUCT);
        if key.vkCode == u32::from(VK_ESCAPE.0) {
            PostQuitMessage(ESC_EXIT);
        }
    }
    CallNextHookEx(None, code, message, data)
}

pub fn watch() -> super::Result<()> {
    // The parent owns the write end for this watcher's lifetime. Windows closes
    // it even if the parent crashes. Exiting the process also removes its hook.
    std::thread::Builder::new().name("parent-lifetime".into()).spawn(|| {
        let mut byte = [0; 1];
        loop {
            match io::stdin().read(&mut byte) {
                Ok(0) => std::process::exit(0),
                Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                Err(_) => std::process::exit(1),
                Ok(_) => continue,
            }
        }
    })?;
    // Low-level hooks run on the installing thread as it pumps messages.
    // Keep pipe I/O outside the callback so foreground input can continue.
    unsafe {
        let hook = SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard_hook), GetModuleHandleW(None)?, 0)?;
        let result = wait_for_escape();
        UnhookWindowsHookEx(hook)?;
        result
    }
}

unsafe fn wait_for_escape() -> super::Result<()> {
    let mut output = io::stdout().lock();
    // Treat Esc held at turn admission like an initial press, before auto-repeat.
    if GetAsyncKeyState(i32::from(VK_ESCAPE.0)) < 0 {
        writeln!(output, "ESC")?;
        output.flush()?;
        return Ok(());
    }
    writeln!(output, "READY")?;
    output.flush()?;
    let mut message = MSG::default();
    loop {
        match GetMessageW(&mut message, None, 0, 0).0 {
            -1 => return Err(io::Error::last_os_error().into()),
            0 if message.wParam.0 == ESC_EXIT as usize => {
                writeln!(output, "ESC")?;
                output.flush()?;
                return Ok(());
            }
            0 => return Err("Esc watcher stopped unexpectedly.".into()),
            _ => continue,
        }
    }
}
