//! KIT-1 desktop shell. Rust holds only what needs it: the window now, and the global
//! push-to-talk hotkey from ticket M1-05. Everything else lives in the TypeScript app.

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("KIT-1 failed to start the desktop window");
}
