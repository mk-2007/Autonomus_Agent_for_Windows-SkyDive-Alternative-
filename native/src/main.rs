mod escape;

use serde::Deserialize;
use serde_json::{json, Value};
use std::{error::Error, io, path::Path};
use windows::{
    core::{BSTR, PWSTR, VARIANT},
    Win32::{
        Foundation::{CloseHandle, HWND},
        System::{
            Com::{CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED},
            Threading::{OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION},
        },
        UI::{
            Accessibility::*,
            HiDpi::{SetThreadDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2},
            WindowsAndMessaging::{GetAncestor, IsIconic, GA_ROOT},
        },
    },
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

#[derive(Deserialize)]
struct Window {
    handle: isize,
    pid: u32,
    app: String,
    title: String,
}

#[derive(Deserialize)]
struct Request {
    operation: String,
    window: Window,
}

// All UIA objects live on this worker's COM-initialized main thread.
unsafe fn validate(element: &IUIAutomationElement, window: &Window, hwnd: HWND) -> Result<()> {
    if window.app != "paint"
        || element.CurrentProcessId()? as u32 != window.pid
        || element.CurrentNativeWindowHandle()? != hwnd
        || GetAncestor(hwnd, GA_ROOT) != hwnd
        || IsIconic(hwnd).as_bool()
        || !element.CurrentIsEnabled()?.as_bool()
        || element.CurrentIsOffscreen()?.as_bool()
        || element.CurrentClassName()?.to_string() != "MSPaintApp"
        || element.CurrentName()?.to_string() != window.title
    {
        return Err("Selected Paint window changed or became unavailable.".into());
    }
    let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, window.pid)?;
    let mut buffer = vec![0u16; 32768];
    let mut size = buffer.len() as u32;
    let result = QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, PWSTR(buffer.as_mut_ptr()), &mut size);
    CloseHandle(process)?;
    result?;
    let path = String::from_utf16(&buffer[..size as usize])?;
    if !Path::new(&path).file_name().and_then(|s| s.to_str())
        .is_some_and(|s| s.eq_ignore_ascii_case("mspaint.exe"))
    {
        return Err("Selected process is not Paint.".into());
    }
    Ok(())
}

unsafe fn observe(req: &Request) -> Result<Value> {
    if !matches!(req.operation.as_str(), "snapshot" | "controls") {
        return Err("Unsupported native operation.".into());
    }
    let hwnd = HWND(req.window.handle as *mut _);
    let automation: IUIAutomation = CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER)?;
    let window = automation.ElementFromHandle(hwnd)?;
    validate(&window, &req.window, hwnd)?;
    let mut controls = Vec::new();
    let mut selected = None;
    for id in ["PencilTool", "EraserTool"] {
        let condition = automation.CreatePropertyCondition(UIA_AutomationIdPropertyId, &VARIANT::from(BSTR::from(id)))?;
        let matches = window.FindAll(TreeScope_Descendants, &condition)?;
        let mut visible = Vec::new();
        for index in 0..matches.Length()? {
            let element = matches.GetElement(index)?;
            let rect = element.CurrentBoundingRectangle()?;
            if element.CurrentIsEnabled()?.as_bool() && !element.CurrentIsOffscreen()?.as_bool()
                && rect.right > rect.left && rect.bottom > rect.top
            {
                visible.push((element, rect));
            }
        }
        if visible.len() != 1 { continue; }
        let (element, rect) = visible.pop().unwrap();
        if element.CurrentControlType()? != UIA_ButtonControlTypeId { continue; }
        controls.push(json!({"id": id, "name": element.CurrentName()?.to_string(),
            "rect": [rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top]}));
        if req.operation == "snapshot" {
            let toggle: IUIAutomationTogglePattern = element.GetCurrentPatternAs(UIA_TogglePatternId)?;
            if toggle.CurrentToggleState()? == ToggleState_On { selected = Some(id); }
        }
    }
    validate(&window, &req.window, hwnd)?;
    Ok(if req.operation == "controls" { json!(controls) }
       else { json!({"controls": controls, "state": {"selected_tool": selected}}) })
}

fn run() -> Result<()> {
    if let Some(command) = std::env::args_os().nth(1) {
        return if command == "watch-esc" {
            escape::watch()
        } else {
            Err("Unknown native command.".into())
        };
    }
    let req = serde_json::from_reader(io::stdin().lock())?;
    unsafe {
        if SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2).is_invalid() { return Err(io::Error::last_os_error().into()); }
        CoInitializeEx(None, COINIT_MULTITHREADED).ok()?;
        let response = observe(&req);
        CoUninitialize();
        serde_json::to_writer(io::stdout().lock(), &response?)?;
    }
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("{error}");
        std::process::exit(1);
    }
}

