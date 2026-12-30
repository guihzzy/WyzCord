use std::fs;
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc::Sender;
use std::thread;
use std::time::Duration;

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Branch {
    Dev,
    Stable,
    Canary,
    Ptb,
}

impl Branch {
    pub const ALL: [Branch; 4] = [Branch::Dev, Branch::Stable, Branch::Canary, Branch::Ptb];

    pub fn key(self) -> &'static str {
        match self {
            Branch::Dev => "dev",
            Branch::Stable => "stable",
            Branch::Canary => "canary",
            Branch::Ptb => "ptb",
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Branch::Dev => "Discord Development",
            Branch::Stable => "Discord Stable",
            Branch::Canary => "Discord Canary",
            Branch::Ptb => "Discord PTB",
        }
    }

    pub fn short_tag(self) -> &'static str {
        match self {
            Branch::Dev => "DEV",
            Branch::Stable => "STABLE",
            Branch::Canary => "CANARY",
            Branch::Ptb => "PTB",
        }
    }

    pub fn program(self) -> &'static str {
        match self {
            Branch::Dev => "DiscordDevelopment",
            Branch::Stable => "Discord",
            Branch::Canary => "DiscordCanary",
            Branch::Ptb => "DiscordPTB",
        }
    }

    pub fn updater_channel(self) -> &'static str {
        match self {
            Branch::Dev => "development",
            Branch::Stable => "stable",
            Branch::Canary => "canary",
            Branch::Ptb => "ptb",
        }
    }
}

#[derive(Clone, Debug)]
pub struct BranchInfo {
    pub branch: Branch,
    pub installed: bool,
    pub phoenix_version: Option<String>,
    pub has_bootstrap: bool,
    pub injected: bool,
}

pub enum WorkerEvent {
    Status(String),
    Log(String),
    Done(Result<String, String>),
}

pub fn local_appdata() -> PathBuf {
    PathBuf::from(std::env::var("LOCALAPPDATA").unwrap_or_default())
}

pub fn wyzcord_data_dir() -> PathBuf {
    local_appdata().join("wyzcord")
}

pub fn wyzcord_app_dir() -> PathBuf {
    wyzcord_data_dir().join("app")
}

fn parse_version_nums(name: &str) -> Vec<u64> {
    let mut nums = Vec::new();
    let mut cur = String::new();
    for ch in name.chars() {
        if ch.is_ascii_digit() {
            cur.push(ch);
        } else if !cur.is_empty() {
            if let Ok(v) = cur.parse::<u64>() {
                nums.push(v);
            }
            cur.clear();
        }
    }
    if !cur.is_empty() {
        if let Ok(v) = cur.parse::<u64>() {
            nums.push(v);
        }
    }
    nums
}

fn newest_phoenix(branch: Branch) -> Option<(String, PathBuf)> {
    let root = local_appdata().join(branch.program());
    let exe_name = format!("{}.exe", branch.program());
    let entries = fs::read_dir(&root).ok()?;
    let mut found: Vec<(Vec<u64>, String, PathBuf)> = Vec::new();
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.starts_with("phoenix-") {
            continue;
        }
        let dir = entry.path();
        if dir.join(&exe_name).is_file() {
            let ver = name.trim_start_matches("phoenix-").to_string();
            found.push((parse_version_nums(&name), ver, dir));
        }
    }
    found.sort_by(|a, b| b.0.cmp(&a.0));
    found.into_iter().next().map(|(_, v, p)| (v, p))
}

fn find_bootstrap(branch: Branch) -> Option<PathBuf> {
    let root = local_appdata().join(branch.program());
    let entries = fs::read_dir(&root).ok()?;
    let mut apps: Vec<(Vec<u64>, PathBuf)> = Vec::new();
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if name.starts_with("app-") {
            let boot = entry.path().join("updater_bootstrap.exe");
            if boot.is_file() {
                apps.push((parse_version_nums(&name), boot));
            }
        }
    }
    apps.sort_by(|a, b| b.0.cmp(&a.0));
    if let Some((_, p)) = apps.into_iter().next() {
        return Some(p);
    }
    let fallback = root.join("updater_bootstrap.exe");
    fallback.is_file().then_some(fallback)
}

fn injected_branches() -> Vec<String> {
    let manifest = wyzcord_data_dir().join("launcher.json");
    let Ok(raw) = fs::read_to_string(manifest) else {
        return Vec::new();
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return Vec::new();
    };
    if let Some(map) = val.get("branches").and_then(|v| v.as_object()) {
        let keys: Vec<String> = map.keys().cloned().collect();
        if !keys.is_empty() {
            return keys;
        }
    }
    if let Some(d) = val.get("discord").and_then(|v| v.as_str()) {
        return vec![d.to_string()];
    }
    if val
        .get("files")
        .and_then(|v| v.as_array())
        .map(|a| !a.is_empty())
        .unwrap_or(false)
    {
        return vec!["stable".to_string()];
    }
    Vec::new()
}

pub fn scan_branches() -> Vec<BranchInfo> {
    let current = injected_branches();
    let has_exe = wyzcord_app_dir().join("wyzcord.exe").is_file();
    Branch::ALL
        .iter()
        .map(|&branch| {
            let root = local_appdata().join(branch.program());
            let installed = root.is_dir();
            let phoenix_version = newest_phoenix(branch).map(|(v, _)| v);
            let has_bootstrap = find_bootstrap(branch).is_some();
            let injected = has_exe && current.iter().any(|k| k == branch.key());
            BranchInfo {
                branch,
                installed,
                phoenix_version,
                has_bootstrap,
                injected,
            }
        })
        .collect()
}

/// Finds the repo root containing dist\wyzcord.exe & windows\wyzcord.dll if running from build tree.
fn find_source_root() -> Option<PathBuf> {
    let mut candidates = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        let mut cur = exe.parent().map(Path::to_path_buf);
        for _ in 0..5 {
            if let Some(dir) = cur {
                candidates.push(dir.clone());
                cur = dir.parent().map(Path::to_path_buf);
            }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd.clone());
        if let Some(p) = cwd.parent() {
            candidates.push(p.to_path_buf());
        }
    }
    for dir in candidates {
        if dir.join("dist").join("wyzcord.exe").is_file()
            && dir.join("windows").join("wyzcord.dll").is_file()
            && dir.join("windows").join("wyzcord-inject.exe").is_file()
            && dir.join("dist").join("proxy").join("wyzcord-proxy.exe").is_file()
        {
            return Some(dir);
        }
    }
    None
}

fn copy_dir_recursive(src: &Path, dst: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let ty = entry.file_type()?;
        let to = dst.join(entry.file_name());
        if ty.is_dir() {
            copy_dir_recursive(&entry.path(), &to)?;
        } else {
            fs::copy(entry.path(), &to)?;
        }
    }
    Ok(())
}

fn kill_processes(_branch: Branch, tx: &Sender<WorkerEvent>) {
    let targets = [
        "Discord.exe",
        "DiscordDevelopment.exe",
        "DiscordCanary.exe",
        "DiscordPTB.exe",
        "wyzcord.exe",
        "wyzcord-proxy.exe",
        "wyzcord-inject.exe",
    ];
    for name in targets {
        let _ = Command::new("taskkill")
            .args(["/F", "/T", "/IM", name])
            .creation_flags(CREATE_NO_WINDOW)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
    let _ = tx.send(WorkerEvent::Log(
        "Processos do Discord e wyzcord encerrados.".into(),
    ));
    thread::sleep(Duration::from_millis(1500));
}

fn kill_branch_process(branch: Branch, tx: &Sender<WorkerEvent>) {
    let exe = format!("{}.exe", branch.program());
    let _ = Command::new("taskkill")
        .args(["/F", "/T", "/IM", &exe])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
    let _ = tx.send(WorkerEvent::Log(format!("Processo {exe} encerrado.")));
    thread::sleep(Duration::from_millis(1200));
}

pub fn install_branch(branch: Branch, tx: Sender<WorkerEvent>) {
    thread::spawn(move || {
        let res = (|| -> Result<String, String> {
            let app_dir = wyzcord_app_dir();
            let source_root = find_source_root();

            let mut reopen_others: Vec<Branch> = Vec::new();
            if source_root.is_some() {
                let prev_injected = injected_branches();
                for &b in &Branch::ALL {
                    if b != branch
                        && prev_injected.iter().any(|k| k == b.key())
                        && is_process_running(&format!("{}.exe", b.program()))
                    {
                        reopen_others.push(b);
                    }
                }
                let _ = tx.send(WorkerEvent::Status(format!(
                    "Fechando Discord para atualizar binários..."
                )));
                kill_processes(branch, &tx);
            } else {
                let _ = tx.send(WorkerEvent::Status(format!(
                    "Fechando {}...",
                    branch.label()
                )));
                kill_branch_process(branch, &tx);
            }

            if let Some(src) = source_root {
                let _ = tx.send(WorkerEvent::Status("Copiando arquivos do WyzCord...".into()));
                let _ = tx.send(WorkerEvent::Log(format!("Origem: {}", src.display())));
                fs::create_dir_all(&app_dir).map_err(|e| e.to_string())?;
                fs::copy(src.join("dist").join("wyzcord.exe"), app_dir.join("wyzcord.exe"))
                    .map_err(|e| format!("Falha ao copiar wyzcord.exe: {e}"))?;
                fs::copy(
                    src.join("windows").join("wyzcord.dll"),
                    app_dir.join("wyzcord.dll"),
                )
                .map_err(|e| format!("Falha ao copiar wyzcord.dll: {e}"))?;
                fs::copy(
                    src.join("windows").join("wyzcord-inject.exe"),
                    app_dir.join("wyzcord-inject.exe"),
                )
                .map_err(|e| format!("Falha ao copiar wyzcord-inject.exe: {e}"))?;
                if src.join("VERSION").is_file() {
                    let _ = fs::copy(src.join("VERSION"), app_dir.join("VERSION"));
                }
                let proxy_dst = app_dir.join("proxy");
                if proxy_dst.exists() {
                    let _ = fs::remove_dir_all(&proxy_dst);
                }
                copy_dir_recursive(&src.join("dist").join("proxy"), &proxy_dst)
                    .map_err(|e| format!("Falha ao copiar proxy: {e}"))?;
                let _ = tx.send(WorkerEvent::Log(format!(
                    "Binários instalados em {}",
                    app_dir.display()
                )));
            } else if !app_dir.join("wyzcord.exe").is_file() {
                return Err(
                    "Binários do WyzCord não encontrados. Compile o projeto com build.ps1 primeiro."
                        .into(),
                );
            }

            // Register InstallDir
            let _ = Command::new("reg")
                .args([
                    "add",
                    r"HKCU\Software\wyzcord",
                    "/v",
                    "InstallDir",
                    "/t",
                    "REG_SZ",
                    "/d",
                    &app_dir.to_string_lossy(),
                    "/f",
                ])
                .creation_flags(CREATE_NO_WINDOW)
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();

            // Inject chosen branch (preserving any other already-injected branches)
            let wyz_exe = app_dir.join("wyzcord.exe");
            let _ = tx.send(WorkerEvent::Status(format!(
                "Injetando no {}...",
                branch.label()
            )));
            let out = Command::new(&wyz_exe)
                .args(["inject", "--discord", branch.key()])
                .env("WYZCORD_DISCORD", branch.key())
                .creation_flags(CREATE_NO_WINDOW)
                .output()
                .map_err(|e| format!("Erro ao executar wyzcord.exe inject: {e}"))?;

            let stdout = String::from_utf8_lossy(&out.stdout);
            let stderr = String::from_utf8_lossy(&out.stderr);
            for line in stdout.lines().chain(stderr.lines()) {
                if !line.trim().is_empty() {
                    let _ = tx.send(WorkerEvent::Log(line.to_string()));
                }
            }
            if !out.status.success() {
                return Err(format!(
                    "wyzcord.exe inject falhou (código {:?})",
                    out.status.code()
                ));
            }

            // Reset Phoenix crash-loop boot-state if present
            let boot_state = local_appdata()
                .join(branch.program())
                .join("phoenix")
                .join("boot-state");
            let _ = fs::remove_file(boot_state);

            // Launch Discord with WyzCord automatically and verify proxy + Discord started
            let _ = tx.send(WorkerEvent::Status(format!(
                "Abrindo {} com WyzCord...",
                branch.label()
            )));
            Command::new(&wyz_exe)
                .args(["--discord", branch.key()])
                .env("WYZCORD_DISCORD", branch.key())
                .creation_flags(CREATE_NO_WINDOW)
                .spawn()
                .map_err(|e| format!("Injetado, mas falhou ao abrir wyzcord.exe: {e}"))?;

            for other in reopen_others {
                thread::sleep(Duration::from_millis(1200));
                let _ = fs::remove_file(
                    local_appdata()
                        .join(other.program())
                        .join("phoenix")
                        .join("boot-state"),
                );
                let _ = Command::new(&wyz_exe)
                    .args(["--discord", other.key()])
                    .env("WYZCORD_DISCORD", other.key())
                    .creation_flags(CREATE_NO_WINDOW)
                    .spawn();
            }

            thread::sleep(Duration::from_secs(4));
            let proxy_up = is_process_running("wyzcord-proxy.exe");
            let _ = tx.send(WorkerEvent::Log(format!(
                "wyzcord-proxy.exe ativo: {}",
                if proxy_up { "sim" } else { "aguardando..." }
            )));

            Ok(format!("WyzCord instalado e aberto no {}!", branch.label()))
        })();
        let _ = tx.send(WorkerEvent::Done(res));
    });
}

fn is_process_running(image: &str) -> bool {
    Command::new("tasklist")
        .args(["/FI", &format!("IMAGENAME eq {image}"), "/NH"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map(|o| {
            String::from_utf8_lossy(&o.stdout)
                .to_lowercase()
                .contains(&image.to_lowercase())
        })
        .unwrap_or(false)
}

pub fn uninstall_branch(branch: Branch, tx: Sender<WorkerEvent>) {
    thread::spawn(move || {
        let res = (|| -> Result<String, String> {
            let _ = tx.send(WorkerEvent::Status(format!(
                "Removendo injeção do {}...",
                branch.label()
            )));
            kill_branch_process(branch, &tx);

            let wyz_exe = wyzcord_app_dir().join("wyzcord.exe");
            if wyz_exe.is_file() {
                let out = Command::new(&wyz_exe)
                    .args(["uninject", "--discord", branch.key()])
                    .env("WYZCORD_DISCORD", branch.key())
                    .creation_flags(CREATE_NO_WINDOW)
                    .output()
                    .map_err(|e| format!("Erro ao desinjetar: {e}"))?;
                for line in String::from_utf8_lossy(&out.stdout).lines() {
                    if !line.trim().is_empty() {
                        let _ = tx.send(WorkerEvent::Log(line.to_string()));
                    }
                }
            }
            Ok(format!(
                "WyzCord removido do {}. Suas configs em ~/.config/wyzcord foram mantidas.",
                branch.label()
            ))
        })();
        let _ = tx.send(WorkerEvent::Done(res));
    });
}

pub fn download_phoenix(branch: Branch, tx: Sender<WorkerEvent>) {
    thread::spawn(move || {
        let res = (|| -> Result<String, String> {
            let boot = find_bootstrap(branch).ok_or_else(|| {
                format!(
                    "updater_bootstrap.exe não encontrado em {}. Abra o Discord uma vez para atualizar.",
                    branch.label()
                )
            })?;
            let _ = tx.send(WorkerEvent::Status(format!(
                "Baixando Phoenix para {}...",
                branch.label()
            )));
            kill_processes(branch, &tx);

            let root = local_appdata().join(branch.program());
            let mut child = Command::new(&boot)
                .args([
                    "--no-gui",
                    "--distribution",
                    "phoenix",
                    &root.to_string_lossy(),
                    branch.updater_channel(),
                ])
                .creation_flags(CREATE_NO_WINDOW)
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .spawn()
                .map_err(|e| format!("Falha ao iniciar updater_bootstrap: {e}"))?;

            if let Some(stderr) = child.stderr.take() {
                let reader = BufReader::new(stderr);
                for line in reader.lines().map_while(Result::ok) {
                    let trimmed = line.trim();
                    if !trimmed.is_empty() {
                        let _ = tx.send(WorkerEvent::Status(trimmed.to_string()));
                        let _ = tx.send(WorkerEvent::Log(trimmed.to_string()));
                    }
                }
            }

            let status = child.wait().map_err(|e| e.to_string())?;
            if status.success() {
                kill_processes(branch, &tx);
                Ok(format!("Discord Phoenix baixado para {}!", branch.label()))
            } else {
                Err(format!(
                    "Download do Phoenix falhou (código {:?}).",
                    status.code()
                ))
            }
        })();
        let _ = tx.send(WorkerEvent::Done(res));
    });
}

pub fn launch_discord(branch: Branch) -> Result<(), String> {
    let wyz_exe = wyzcord_app_dir().join("wyzcord.exe");
    if !wyz_exe.is_file() {
        return Err("WyzCord ainda não está instalado.".into());
    }
    let boot_state = local_appdata()
        .join(branch.program())
        .join("phoenix")
        .join("boot-state");
    let _ = fs::remove_file(boot_state);

    Command::new(&wyz_exe)
        .args(["--discord", branch.key()])
        .env("WYZCORD_DISCORD", branch.key())
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|e| format!("Não foi possível abrir o WyzCord: {e}"))?;
    Ok(())
}
