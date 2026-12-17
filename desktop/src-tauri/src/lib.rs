//! KIT-1 desktop shell. Rust holds only what needs it: the window, and the global push-to-talk
//! hotkey plugin. The hotkey itself is registered from TypeScript (src/ptt/hotkey.ts).

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .run(tauri::generate_context!())
        .expect("KIT-1 failed to start the desktop window");
}
