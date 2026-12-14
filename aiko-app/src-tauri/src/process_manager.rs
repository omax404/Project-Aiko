// Aiko Process Manager — Rust-native lifecycle control with monitoring
// Handles Python fallback discovery (.venv -> system python + PYTHONPATH),
// safe PID/status liveness checks, fast HTTP health probing, and rate-limited restarts.

use sysinfo::{System, ProcessStatus};
use std::path::{Path, PathBuf};
use std::process::{Command, Child, Stdio};
use std::sync::{Arc, Mutex, RwLock};
use std::fs;
use std::time::{Duration, Instant};
use tokio::time::interval;
use serde::{Serialize, Deserialize};

/// Configuration for process monitoring
const HEARTBEAT_INTERVAL_MS: u64 = 5000;  // Check processes every 5s
const RESTART_DELAY_MS: u64 = 2000;       // Wait 2s before restart
const MAX_RESTARTS: u32 = 5;              // Max restarts per 10 minutes
const RESTART_WINDOW_SECS: u64 = 600;       // 10 minute window
const HTTP_PROBE_TIMEOUT_MS: u64 = 400;   // Fast localhost health check timeout

#[derive(Debug, Clone)]
pub struct ProcessInfo {
    pub name: String,
    pub pid: Option<u32>,
    pub status: ProcessStatus,
    pub started_at: Instant,
    pub last_heartbeat: Instant,
    pub restart_count: u32,
    pub restart_history: Vec<Instant>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProcessStatusDto {
    pub name: String,
    pub pid: Option<u32>,
    pub status: String,
    pub uptime_secs: u64,
    pub restart_count: u32,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PythonRuntime {
    pub executable: PathBuf,
    pub pythonpath: String,
}

/// Build an ordered list of candidate Python executables starting with project .venv.
pub fn candidate_python_executables(project_root: &Path) -> Vec<PathBuf> {
    let mut candidates = Vec::new();
    let venv_python = if cfg!(target_os = "windows") {
        project_root.join(".venv").join("Scripts").join("python.exe")
    } else {
        project_root.join(".venv").join("bin").join("python")
    };
    if venv_python.exists() {
        candidates.push(venv_python);
    }

    if cfg!(target_os = "windows") {
        candidates.push(PathBuf::from(r"C:\Program Files\Python311\python.exe"));
        candidates.push(PathBuf::from(r"C:\Program Files\Python312\python.exe"));
        if let Ok(local_app_data) = std::env::var("LOCALAPPDATA") {
            let base = PathBuf::from(local_app_data).join("Programs").join("Python");
            candidates.push(base.join("Python311").join("python.exe"));
            candidates.push(base.join("Python312").join("python.exe"));
        }
        candidates.push(PathBuf::from("python"));
    } else {
        candidates.push(PathBuf::from("python3"));
        candidates.push(PathBuf::from("python"));
    }
    candidates
}

/// Build a PYTHONPATH that ensures both the project root and .venv site-packages are importable,
/// even when falling back to system Python due to broken .venv C-extension DLL loading.
pub fn build_pythonpath_value(project_root: &Path, existing: Option<&str>) -> String {
    let mut parts: Vec<String> = Vec::new();
    parts.push(project_root.to_string_lossy().to_string());

    let win_site = project_root.join(".venv").join("Lib").join("site-packages");
    if win_site.exists() {
        parts.push(win_site.to_string_lossy().to_string());
    } else {
        let unix_lib = project_root.join(".venv").join("lib");
        if let Ok(entries) = fs::read_dir(unix_lib) {
            for entry in entries.flatten() {
                let sp = entry.path().join("site-packages");
                if sp.exists() {
                    parts.push(sp.to_string_lossy().to_string());
                    break;
                }
            }
        }
    }

    if let Some(prev) = existing {
        for segment in std::env::split_paths(prev) {
            let s = segment.to_string_lossy().to_string();
            if !s.is_empty() && !parts.contains(&s) {
                parts.push(s);
            }
        }
    }

    std::env::join_paths(parts)
        .map(|os_s| os_s.to_string_lossy().to_string())
        .unwrap_or_else(|_| project_root.to_string_lossy().to_string())
}

/// Probe candidate Python runtimes to confirm `aiohttp`, `ctypes`, and `ssl` load cleanly.
pub fn resolve_python_runtime(project_root: &Path) -> PythonRuntime {
    let existing_pp = std::env::var("PYTHONPATH").ok();
    let pythonpath = build_pythonpath_value(project_root, existing_pp.as_deref());

    for candidate in candidate_python_executables(project_root) {
        // Avoid probing non-existent explicit paths; allow bare names like "python".
        if candidate.components().count() > 1 && !candidate.exists() {
            continue;
        }
        let probe = Command::new(&candidate)
            .args(["-c", "import aiohttp, ctypes, ssl"])
            .current_dir(project_root)
            .env("PYTHONPATH", &pythonpath)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
        if let Ok(status) = probe {
            if status.success() {
                return PythonRuntime {
                    executable: candidate,
                    pythonpath,
                };
            }
        }
    }

    let fallback = candidate_python_executables(project_root)
        .into_iter()
        .next()
        .unwrap_or_else(|| PathBuf::from("python"));
    PythonRuntime {
        executable: fallback,
        pythonpath,
    }
}

/// Extract `{"port": N}` from `data/port.json` if valid.
pub fn parse_port_from_json(raw: &str) -> Option<u16> {
    let val: serde_json::Value = serde_json::from_str(raw).ok()?;
    let port_u64 = val.get("port")?.as_u64()?;
    u16::try_from(port_u64).ok().filter(|&p| p > 0)
}

/// Read the active port persisted by Neural Hub (`data/port.json`).
pub fn read_hub_port(project_root: &Path) -> Option<u16> {
    let content = fs::read_to_string(project_root.join("data").join("port.json")).ok()?;
    parse_port_from_json(&content)
}

/// True only if sysinfo reports a non-dead process status (Sleeping/Idle processes are alive).
pub fn is_sysinfo_status_alive(status: ProcessStatus) -> bool {
    !matches!(status, ProcessStatus::Dead | ProcessStatus::Zombie)
}

/// Match only Python processes whose command line or working directory belongs to this repo.
pub fn is_stale_aiko_process(
    name: &str,
    pid: u32,
    our_pid: u32,
    cwd: Option<&Path>,
    cmd_args: &[String],
    project_root: &Path,
) -> bool {
    if pid == our_pid {
        return false;
    }
    let lower_name = name.to_lowercase();
    let is_python = if cfg!(target_os = "windows") {
        lower_name == "python.exe" || lower_name == "python" || lower_name == "pythonw.exe"
    } else {
        lower_name.starts_with("python")
    };
    if !is_python {
        return false;
    }

    let cmd_joined = cmd_args.join(" ").to_lowercase();
    if cmd_joined.contains("core.neural_hub")
        || cmd_joined.contains("neural_hub.py")
        || cmd_joined.contains("discord_bot.py")
        || cmd_joined.contains("telegram_bot.py")
    {
        return true;
    }

    if let Some(c) = cwd {
        let cwd_norm = c.to_string_lossy().to_lowercase();
        let root_norm = project_root.to_string_lossy().to_lowercase();
        if !root_norm.is_empty() && cwd_norm == root_norm {
            return true;
        }
    }

    false
}

/// Rate-limit restart attempts inside a sliding time window.
pub fn check_restart_window(restart_history: &[Instant], now: Instant) -> bool {
    let window = Duration::from_secs(RESTART_WINDOW_SECS);
    let recent_restarts = restart_history
        .iter()
        .filter(|&&t| now.duration_since(t) < window)
        .count() as u32;
    recent_restarts < MAX_RESTARTS
}

/// Holds all managed child processes with monitoring
pub struct ProcessManager {
    hub: Mutex<Option<Child>>,
    bots: Mutex<Vec<(String, Child)>>,
    ollama: Mutex<Option<Child>>,
    project_root: PathBuf,
    python_exe: PathBuf,
    pythonpath: String,
    // Process monitoring state
    process_info: RwLock<Vec<ProcessInfo>>,
    monitoring_active: RwLock<bool>,
}

impl ProcessManager {
    pub fn new(project_root: PathBuf) -> Self {
        let runtime = resolve_python_runtime(&project_root);
        println!(
            "[Aiko/Rust] Resolved Python runtime: {:?} (PYTHONPATH={})",
            runtime.executable, runtime.pythonpath
        );

        ProcessManager {
            hub: Mutex::new(None),
            bots: Mutex::new(Vec::new()),
            ollama: Mutex::new(None),
            project_root,
            python_exe: runtime.executable,
            pythonpath: runtime.pythonpath,
            process_info: RwLock::new(Vec::new()),
            monitoring_active: RwLock::new(false),
        }
    }

    fn apply_python_env<'a>(&self, cmd: &'a mut Command) -> &'a mut Command {
        cmd.current_dir(&self.project_root)
            .env("PYTHONPATH", &self.pythonpath)
            .env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8")
    }

    /// Kill any stale Aiko Python processes left behind by prior crashed runs.
    pub fn cleanup_stale_processes(&self) {
        let mut sys = System::new_all();
        sys.refresh_all();
        let our_pid = std::process::id();

        for (pid, process) in sys.processes() {
            let name = process.name().to_string_lossy();
            let cmd_args: Vec<String> = process
                .cmd()
                .iter()
                .map(|s| s.to_string_lossy().to_string())
                .collect();
            if is_stale_aiko_process(
                &name,
                pid.as_u32(),
                our_pid,
                process.cwd(),
                &cmd_args,
                &self.project_root,
            ) {
                println!("[Aiko/Rust] Killing stale Aiko process: {} (PID: {})", name, pid);
                process.kill();
            }
        }
    }

    /// Start the Neural Hub (module `core.neural_hub`)
    pub fn start_hub(&self) -> Result<(), String> {
        let log_dir = self.project_root.join(".logs");
        fs::create_dir_all(&log_dir).ok();

        let log_file = fs::File::create(log_dir.join("neural_hub.log"))
            .map_err(|e| format!("Failed to create log file: {}", e))?;
        let log_err = log_file.try_clone()
            .map_err(|e| format!("Failed to clone log file: {}", e))?;

        let child;

        #[cfg(debug_assertions)]
        {
            let hub_script = self.project_root.join("core").join("neural_hub.py");
            if !hub_script.exists() {
                return Err(format!("Neural Hub not found at {:?}", hub_script));
            }
            let mut cmd = Command::new(&self.python_exe);
            self.apply_python_env(&mut cmd)
                .args(["-m", "core.neural_hub"])
                .stdout(Stdio::from(log_file))
                .stderr(Stdio::from(log_err));
            child = cmd
                .spawn()
                .map_err(|e| format!("Failed to spawn Neural Hub: {}", e))?;
        }

        #[cfg(not(debug_assertions))]
        {
            // In release mode, locate the sidecar binary packaged by Tauri in the same directory
            let current_exe = std::env::current_exe()
                .map_err(|e| format!("Failed to locate current executable: {}", e))?;
            let bin_dir = current_exe
                .parent()
                .ok_or_else(|| "Failed to resolve executable directory".to_string())?;
            let mut sidecar_path = bin_dir.join("neural_hub.exe");

            if !sidecar_path.exists() {
                if let Ok(entries) = std::fs::read_dir(bin_dir) {
                    for entry in entries.flatten() {
                        let path = entry.path();
                        if path.file_name().unwrap_or_default().to_string_lossy().starts_with("neural_hub") {
                            sidecar_path = path;
                            break;
                        }
                    }
                }
            }

            if sidecar_path.exists() {
                child = Command::new(&sidecar_path)
                    .current_dir(&self.project_root)
                    .stdout(Stdio::from(log_file))
                    .stderr(Stdio::from(log_err))
                    .spawn()
                    .map_err(|e| format!("Failed to spawn Neural Hub Sidecar at {:?}: {}", sidecar_path, e))?;
            } else {
                // Fallback to Python runtime if sidecar binary isn't co-located
                let mut cmd = Command::new(&self.python_exe);
                self.apply_python_env(&mut cmd)
                    .args(["-m", "core.neural_hub"])
                    .stdout(Stdio::from(log_file))
                    .stderr(Stdio::from(log_err));
                child = cmd
                    .spawn()
                    .map_err(|e| format!("Failed to spawn Neural Hub via Python fallback: {}", e))?;
            }
        }

        let pid = child.id();
        *self.hub.lock().unwrap() = Some(child);

        self.register_process("neural_hub", pid);
        println!("[Aiko/Rust] Neural Hub started (PID: {})", pid);

        Ok(())
    }

    /// Start Ollama serve
    pub fn start_ollama(&self) {
        let log_dir = self.project_root.join(".logs");
        fs::create_dir_all(&log_dir).ok();

        if let Ok(log_file) = fs::File::create(log_dir.join("ollama.log")) {
            let log_err = log_file.try_clone().unwrap_or_else(|_| {
                fs::File::create(log_dir.join("ollama_err.log")).unwrap()
            });

            if let Ok(child) = Command::new("ollama")
                .arg("serve")
                .stdout(Stdio::from(log_file))
                .stderr(Stdio::from(log_err))
                .spawn()
            {
                let pid = child.id();
                *self.ollama.lock().unwrap() = Some(child);
                self.register_process("ollama", pid);
                println!("[Aiko/Rust] Ollama started (PID: {})", pid);
            }
        }
    }

    /// Start satellite bots (Discord + Telegram)
    pub fn start_bots(&self) {
        let log_dir = self.project_root.join(".logs");
        fs::create_dir_all(&log_dir).ok();

        let bot_configs = vec![
            ("discord_bot.py", "discord_bot", "discord_bot.log"),
            ("telegram_bot.py", "telegram_bot", "telegram_bot.log"),
        ];

        let mut bots = self.bots.lock().unwrap();
        for (script, name, log_name) in bot_configs {
            let script_path = self.project_root.join(script);
            if !script_path.exists() {
                continue;
            }

            if let Ok(log_file) = fs::File::create(log_dir.join(log_name)) {
                let log_err = log_file.try_clone().unwrap_or_else(|_| {
                    fs::File::create(log_dir.join(format!("{}_err", log_name))).unwrap()
                });

                let mut cmd = Command::new(&self.python_exe);
                self.apply_python_env(&mut cmd)
                    .arg(&script_path)
                    .stdout(Stdio::from(log_file))
                    .stderr(Stdio::from(log_err));
                if let Ok(child) = cmd.spawn() {
                    let pid = child.id();
                    bots.push((name.to_string(), child));
                    self.register_process(name, pid);
                    println!("[Aiko/Rust] {} started (PID: {})", name, pid);
                }
            }
        }
    }

    /// Register a process for monitoring
    fn register_process(&self, name: &str, pid: u32) {
        let info = ProcessInfo {
            name: name.to_string(),
            pid: Some(pid),
            status: ProcessStatus::Run,
            started_at: Instant::now(),
            last_heartbeat: Instant::now(),
            restart_count: 0,
            restart_history: Vec::new(),
        };

        let mut processes = self.process_info.write().unwrap();
        processes.retain(|p| p.name != name);
        processes.push(info);
    }

    /// Reap dead child handles so wait/try_wait prevents zombies and detects exit immediately.
    fn is_tracked_child_alive(&self, name: &str) -> Option<bool> {
        match name {
            "neural_hub" => {
                let mut guard = self.hub.lock().unwrap();
                if let Some(child) = guard.as_mut() {
                    return Some(matches!(child.try_wait(), Ok(None)));
                }
            }
            "ollama" => {
                let mut guard = self.ollama.lock().unwrap();
                if let Some(child) = guard.as_mut() {
                    return Some(matches!(child.try_wait(), Ok(None)));
                }
            }
            "discord_bot" | "telegram_bot" => {
                let mut guard = self.bots.lock().unwrap();
                if let Some((_, child)) = guard.iter_mut().find(|(n, _)| n == name) {
                    return Some(matches!(child.try_wait(), Ok(None)));
                }
            }
            _ => {}
        }
        None
    }

    /// Start background monitoring task
    pub async fn start_monitoring(self: Arc<Self>) {
        let mut interval = interval(Duration::from_millis(HEARTBEAT_INTERVAL_MS));
        let mut sys = System::new_all();

        *self.monitoring_active.write().unwrap() = true;
        println!("[Aiko/Rust] Process monitoring started");

        loop {
            interval.tick().await;

            if !*self.monitoring_active.read().unwrap() {
                break;
            }

            sys.refresh_all();

            let processes_to_check: Vec<ProcessInfo> = {
                self.process_info.read().unwrap().clone()
            };

            for info in processes_to_check {
                // Prefer direct Child::try_wait() over sysinfo status because sleeping
                // event-loop processes report Sleep/Idle instead of Run on Windows.
                let is_alive = if let Some(child_alive) = self.is_tracked_child_alive(&info.name) {
                    child_alive
                } else if let Some(pid) = info.pid {
                    sys.process(sysinfo::Pid::from(pid as usize))
                        .map(|p| is_sysinfo_status_alive(p.status()))
                        .unwrap_or(false)
                } else {
                    false
                };

                if !is_alive && info.status == ProcessStatus::Run {
                    println!("[Aiko/Rust] ⚠️ Process {} (PID: {:?}) died!", info.name, info.pid);

                    if check_restart_window(&info.restart_history, Instant::now()) {
                        println!("[Aiko/Rust] Restarting {}...", info.name);
                        self.restart_process(&info.name).await;
                    } else {
                        println!("[Aiko/Rust] ❌ {} exceeded restart limit!", info.name);
                    }
                }
            }
        }
    }

    /// Restart a specific process
    async fn restart_process(&self, name: &str) {
        tokio::time::sleep(Duration::from_millis(RESTART_DELAY_MS)).await;

        {
            let mut processes = self.process_info.write().unwrap();
            if let Some(info) = processes.iter_mut().find(|p| p.name == name) {
                info.restart_count += 1;
                info.restart_history.push(Instant::now());
                info.status = ProcessStatus::Dead;
            }
        }

        match name {
            "neural_hub" => {
                if let Some(mut child) = self.hub.lock().unwrap().take() {
                    let _ = child.kill();
                    let _ = child.wait();
                }
                if let Err(e) = self.start_hub() {
                    eprintln!("[Aiko/Rust] Failed to restart Neural Hub: {}", e);
                }
            }
            "discord_bot" => {
                self.restart_bot("discord_bot.py", "discord_bot", "discord_bot.log");
            }
            "telegram_bot" => {
                self.restart_bot("telegram_bot.py", "telegram_bot", "telegram_bot.log");
            }
            "ollama" => {
                if let Some(mut child) = self.ollama.lock().unwrap().take() {
                    let _ = child.kill();
                    let _ = child.wait();
                }
                self.start_ollama();
            }
            _ => {}
        }
    }

    /// Restart a bot process while reaping exited handles
    fn restart_bot(&self, script: &str, reg_name: &str, log_name: &str) {
        let log_dir = self.project_root.join(".logs");
        let script_path = self.project_root.join(script);
        if !script_path.exists() {
            return;
        }

        {
            let mut bots = self.bots.lock().unwrap();
            bots.retain_mut(|(n, child)| {
                if n == reg_name {
                    let _ = child.kill();
                    let _ = child.wait();
                    return false;
                }
                matches!(child.try_wait(), Ok(None))
            });
        }

        if let Ok(log_file) = fs::File::create(log_dir.join(format!("{}_restart", log_name))) {
            let log_err = log_file.try_clone().unwrap_or_else(|_| {
                fs::File::create(log_dir.join(format!("{}_restart_err", log_name))).unwrap()
            });

            let mut cmd = Command::new(&self.python_exe);
            self.apply_python_env(&mut cmd)
                .arg(&script_path)
                .stdout(Stdio::from(log_file))
                .stderr(Stdio::from(log_err));
            if let Ok(child) = cmd.spawn() {
                let pid = child.id();
                self.bots.lock().unwrap().push((reg_name.to_string(), child));
                self.register_process(reg_name, pid);
                println!("[Aiko/Rust] {} restarted (PID: {})", reg_name, pid);
            }
        }
    }

    /// Stop monitoring
    pub fn stop_monitoring(&self) {
        *self.monitoring_active.write().unwrap() = false;
    }

    /// Get process status for UI
    pub fn get_process_status(&self) -> Vec<ProcessStatusDto> {
        let mut sys = System::new_all();
        sys.refresh_all();

        let info_list = self.process_info.read().unwrap().clone();
        info_list.into_iter().map(|info| {
            let status = if let Some(pid) = info.pid {
                if let Some(process) = sys.process(sysinfo::Pid::from(pid as usize)) {
                    format!("{:?}", process.status())
                } else {
                    "Dead".to_string()
                }
            } else {
                "Not Running".to_string()
            };

            ProcessStatusDto {
                name: info.name,
                pid: info.pid,
                status,
                uptime_secs: info.started_at.elapsed().as_secs(),
                restart_count: info.restart_count,
            }
        }).collect()
    }

    /// Kill all managed processes cleanly
    pub fn shutdown(&self) {
        self.stop_monitoring();

        if let Some(mut child) = self.hub.lock().unwrap().take() {
            println!("[Aiko/Rust] Shutting down Neural Hub...");
            let _ = child.kill();
            let _ = child.wait();
        }

        for (name, mut child) in self.bots.lock().unwrap().drain(..) {
            println!("[Aiko/Rust] Shutting down {}...", name);
            let _ = child.kill();
            let _ = child.wait();
        }

        if let Some(mut child) = self.ollama.lock().unwrap().take() {
            println!("[Aiko/Rust] Shutting down Ollama...");
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

impl Drop for ProcessManager {
    fn drop(&mut self) {
        self.shutdown();
    }
}

/// Fast HTTP health check using data/port.json first, then dynamic ports (start_port..=start_port+10).
pub async fn check_hub_health(host: &str, start_port: u16) -> bool {
    let client = match reqwest::Client::builder()
        .timeout(Duration::from_millis(HTTP_PROBE_TIMEOUT_MS))
        .build()
    {
        Ok(c) => c,
        Err(_) => return false,
    };

    if let Ok(cwd) = std::env::current_dir() {
        for ancestor in cwd.ancestors().take(4) {
            if let Some(port) = read_hub_port(ancestor) {
                let url = format!("http://{}:{}/status", host, port);
                if let Ok(resp) = client.get(&url).send().await {
                    if resp.status().is_success() {
                        return true;
                    }
                }
            }
        }
    }

    for p in start_port..=(start_port + 10) {
        let url = format!("http://{}:{}/status", host, p);
        if let Ok(resp) = client.get(&url).send().await {
            if resp.status().is_success() {
                return true;
            }
        }
    }
    false
}

/// Poll until hub is ready
pub async fn wait_for_hub(host: &str, port: u16, max_attempts: u32) -> bool {
    for _ in 0..max_attempts {
        if check_hub_health(host, port).await {
            return true;
        }
        tokio::time::sleep(Duration::from_millis(200)).await;
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_port_from_json() {
        assert_eq!(parse_port_from_json(r#"{"port": 8005}"#), Some(8005));
        assert_eq!(parse_port_from_json(r#"{"port": 0}"#), None);
        assert_eq!(parse_port_from_json(r#"invalid"#), None);
    }

    #[test]
    fn test_build_pythonpath_value_includes_root_and_existing() {
        let root = PathBuf::from(r"C:\tmp\aiko-test");
        let pp = build_pythonpath_value(&root, Some(r"C:\custom\lib"));
        assert!(pp.contains(r"C:\tmp\aiko-test"));
        assert!(pp.contains(r"C:\custom\lib"));
    }

    #[test]
    fn test_sysinfo_sleeping_process_considered_alive() {
        assert!(is_sysinfo_status_alive(ProcessStatus::Run));
        assert!(is_sysinfo_status_alive(ProcessStatus::Sleep));
        assert!(is_sysinfo_status_alive(ProcessStatus::Idle));
        assert!(!is_sysinfo_status_alive(ProcessStatus::Dead));
        assert!(!is_sysinfo_status_alive(ProcessStatus::Zombie));
    }

    #[test]
    fn test_stale_aiko_process_filtering() {
        let root = PathBuf::from(r"C:\Users\dev\Aiko-desktop");
        assert!(!is_stale_aiko_process("python.exe", 10, 10, Some(&root), &[], &root));
        assert!(is_stale_aiko_process(
            "python.exe",
            42,
            10,
            None,
            &["python".into(), "-m".into(), "core.neural_hub".into()],
            &root
        ));
        assert!(!is_stale_aiko_process(
            "python.exe",
            99,
            10,
            Some(Path::new(r"C:\Users\dev\other-aiko-notes")),
            &["python".into(), "server.py".into()],
            &root
        ));
    }

    #[test]
    fn test_restart_rate_limit_window() {
        let now = Instant::now();
        let under_limit = vec![now; (MAX_RESTARTS - 1) as usize];
        assert!(check_restart_window(&under_limit, now));
        let at_limit = vec![now; MAX_RESTARTS as usize];
        assert!(!check_restart_window(&at_limit, now));
    }
}
