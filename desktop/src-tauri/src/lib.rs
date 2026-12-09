use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Deserialize)]
struct PortFilePayload {
    host: String,
    port: u16,
}

#[derive(Debug, Serialize)]
pub struct HubBootstrapPayload {
    pub host: String,
    pub port: u16,
    pub token: String,
}

fn resolve_data_dir() -> Result<PathBuf, String> {
    if let Ok(explicit) = std::env::var("AIKO_DATA_DIR") {
        let trimmed = explicit.trim();
        if !trimmed.is_empty() {
            return Ok(PathBuf::from(trimmed));
        }
    }
    let base = dirs::data_local_dir()
        .ok_or_else(|| "Unable to resolve platform local data directory".to_string())?;
    Ok(base.join("ProjectAiko").join("AikoDesktop"))
}

/// Read the local Neural Hub port metadata and IPC-only desktop_owner JWT.
/// Settings and API keys are never read or persisted in plaintext by Rust.
#[tauri::command]
pub fn read_hub_bootstrap() -> Result<HubBootstrapPayload, String> {
    let data_dir = resolve_data_dir()?;
    let port_raw = fs::read_to_string(data_dir.join("port.json"))
        .map_err(|_| "Neural Hub port.json not found; is aiko_hub running?".to_string())?;
    let parsed: PortFilePayload = serde_json::from_str(&port_raw)
        .map_err(|_| "Neural Hub port.json is malformed".to_string())?;
    let token = fs::read_to_string(data_dir.join("local_token.txt"))
        .map_err(|_| "Desktop owner token not found".to_string())?
        .trim()
        .to_string();
    if token.is_empty() {
        return Err("Desktop owner token is empty".to_string());
    }
    Ok(HubBootstrapPayload {
        host: parsed.host,
        port: parsed.port,
        token,
    })
}

pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![read_hub_bootstrap])
        .run(tauri::generate_context!())
        .expect("error while running Aiko Desktop");
}
