#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

use std::env;
use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

const APP_VERSION: &str = "1.0.0-beta.1";
const DEFAULT_PORT: u16 = 5050;

#[cfg(target_os = "windows")]
mod win32 {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use std::os::windows::io::AsRawHandle;
    use std::process::Child;

    pub const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x0000_2000;
    const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: i32 = 9;
    const MB_OK: u32 = 0x0000_0000;
    const MB_ICONERROR: u32 = 0x0000_0010;
    const MB_ICONINFORMATION: u32 = 0x0000_0040;
    const SW_SHOWNORMAL: i32 = 1;

    #[repr(C)]
    #[derive(Default)]
    struct JobObjectBasicLimitInformation {
        per_process_user_time_limit: i64,
        per_job_user_time_limit: i64,
        limit_flags: u32,
        minimum_working_set_size: usize,
        maximum_working_set_size: usize,
        active_process_limit: u32,
        affinity: usize,
        priority_class: u32,
        scheduling_class: u32,
    }

    #[repr(C)]
    #[derive(Default)]
    struct IoCounters {
        read_operation_count: u64,
        write_operation_count: u64,
        other_operation_count: u64,
        read_transfer_count: u64,
        write_transfer_count: u64,
        other_transfer_count: u64,
    }

    #[repr(C)]
    #[derive(Default)]
    struct JobObjectExtendedLimitInformation {
        basic_limit_information: JobObjectBasicLimitInformation,
        io_info: IoCounters,
        process_memory_limit: usize,
        job_memory_limit: usize,
        peak_process_memory_used: usize,
        peak_job_memory_used: usize,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn CreateJobObjectW(lp_job_attributes: *mut core::ffi::c_void, lp_name: *const u16) -> isize;
        fn SetInformationJobObject(
            h_job: isize,
            job_object_info_class: i32,
            lp_job_object_info: *const core::ffi::c_void,
            cb_job_object_info_length: u32,
        ) -> i32;
        fn AssignProcessToJobObject(h_job: isize, h_process: isize) -> i32;
        fn CloseHandle(h_object: isize) -> i32;
    }

    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(hwnd: isize, text: *const u16, caption: *const u16, utype: u32) -> i32;
    }

    #[link(name = "shell32")]
    extern "system" {
        fn ShellExecuteW(
            hwnd: isize,
            lp_operation: *const u16,
            lp_file: *const u16,
            lp_parameters: *const u16,
            lp_directory: *const u16,
            n_show_cmd: i32,
        ) -> isize;
    }

    fn wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(core::iter::once(0)).collect()
    }

    pub fn show_error(title: &str, message: &str) {
        let t = wide(title);
        let m = wide(message);
        unsafe {
            MessageBoxW(0, m.as_ptr(), t.as_ptr(), MB_OK | MB_ICONERROR);
        }
    }

    pub fn show_info(title: &str, message: &str) {
        let t = wide(title);
        let m = wide(message);
        unsafe {
            MessageBoxW(0, m.as_ptr(), t.as_ptr(), MB_OK | MB_ICONINFORMATION);
        }
    }

    pub fn open_url_default_browser(url: &str) {
        let op = wide("open");
        let target = wide(url);
        unsafe {
            ShellExecuteW(
                0,
                op.as_ptr(),
                target.as_ptr(),
                core::ptr::null(),
                core::ptr::null(),
                SW_SHOWNORMAL,
            );
        }
    }

    /// Win32 Job Object that guarantees child processes die automatically when CyberLab.exe exits.
    pub struct KillOnCloseJob(isize);

    impl KillOnCloseJob {
        pub fn new() -> Option<Self> {
            unsafe {
                let handle = CreateJobObjectW(core::ptr::null_mut(), core::ptr::null());
                if handle == 0 {
                    return None;
                }
                let mut info = JobObjectExtendedLimitInformation::default();
                info.basic_limit_information.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok = SetInformationJobObject(
                    handle,
                    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                    &info as *const _ as *const core::ffi::c_void,
                    core::mem::size_of::<JobObjectExtendedLimitInformation>() as u32,
                );
                if ok == 0 {
                    CloseHandle(handle);
                    return None;
                }
                Some(Self(handle))
            }
        }

        pub fn assign(&self, child: &Child) {
            unsafe {
                let proc_handle = child.as_raw_handle() as isize;
                let _ = AssignProcessToJobObject(self.0, proc_handle);
            }
        }
    }

    impl Drop for KillOnCloseJob {
        fn drop(&mut self) {
            if self.0 != 0 {
                unsafe {
                    CloseHandle(self.0);
                }
            }
        }
    }
}

#[cfg(not(target_os = "windows"))]
mod win32 {
    use std::process::Child;

    pub fn show_error(title: &str, message: &str) {
        eprintln!("[ERROR] {}: {}", title, message);
    }

    pub fn show_info(title: &str, message: &str) {
        println!("{}: {}", title, message);
    }

    pub fn open_url_default_browser(url: &str) {
        println!("Open {}", url);
    }

    pub struct KillOnCloseJob;
    impl KillOnCloseJob {
        pub fn new() -> Option<Self> {
            Some(Self)
        }
        pub fn assign(&self, _child: &Child) {}
    }
}

struct LaunchArgs {
    server_only: bool,
    portable: bool,
    host: String,
    port: Option<u16>,
    show_version: bool,
    show_help: bool,
}

fn parse_args() -> LaunchArgs {
    let mut out = LaunchArgs {
        server_only: false,
        portable: false,
        host: env::var("CYBER_LAB_HOST_BIND").unwrap_or_else(|_| "127.0.0.1".to_string()),
        port: env::var("PORT").ok().and_then(|v| v.parse::<u16>().ok()),
        show_version: false,
        show_help: false,
    };

    let mut iter = env::args().skip(1);
    while let Some(arg) = iter.next() {
        match arg.as_str() {
            "--server" | "--headless" => out.server_only = true,
            "--portable" => out.portable = true,
            "--version" | "-V" => out.show_version = true,
            "--help" | "-h" => out.show_help = true,
            "--host" => {
                if let Some(h) = iter.next() {
                    out.host = h;
                }
            }
            "--port" | "-p" => {
                if let Some(p) = iter.next().and_then(|v| v.parse::<u16>().ok()) {
                    out.port = Some(p);
                }
            }
            _ => {}
        }
    }
    out
}

fn pick_available_port(host: &str, preferred: u16, allow_fallback: bool) -> u16 {
    let bind_host = if host.is_empty() { "127.0.0.1" } else { host };
    if preferred > 0 && TcpListener::bind((bind_host, preferred)).is_ok() {
        return preferred;
    }
    if !allow_fallback {
        return preferred;
    }
    TcpListener::bind((bind_host, 0))
        .and_then(|l| l.local_addr().map(|a| a.port()))
        .unwrap_or(preferred)
}

fn resolve_data_dir(install_root: &Path, portable_flag: bool) -> PathBuf {
    if let Ok(explicit) = env::var("CYBER_LAB_DATA_DIR") {
        if !explicit.trim().is_empty() {
            return PathBuf::from(explicit.trim());
        }
    }
    if portable_flag || install_root.join("portable.flag").is_file() {
        return install_root.join("data");
    }
    if let Ok(local_app_data) = env::var("LOCALAPPDATA") {
        if !local_app_data.trim().is_empty() {
            return PathBuf::from(local_app_data).join("FS-Tech").join("Cyber-Lab");
        }
    }
    install_root.join("data")
}

fn find_python_exe(install_root: &Path) -> PathBuf {
    let bundled = install_root.join("runtime").join("python").join("python.exe");
    if bundled.is_file() {
        return bundled;
    }
    let bundled_w = install_root.join("runtime").join("python").join("pythonw.exe");
    if bundled_w.is_file() {
        return bundled_w;
    }
    PathBuf::from("python.exe")
}

fn wait_for_health(connect_host: &str, port: u16, child: &mut Child, timeout: Duration) -> Result<(), String> {
    let deadline = Instant::now() + timeout;
    let req = format!(
        "GET /api/v1/health HTTP/1.1\r\nHost: {}:{}\r\nConnection: close\r\n\r\n",
        connect_host, port
    );

    while Instant::now() < deadline {
        if let Ok(Some(status)) = child.try_wait() {
            return Err(format!("Cyber-Lab backend exited prematurely with status {}.", status));
        }
        if let Ok(mut stream) = TcpStream::connect((connect_host, port)) {
            let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
            let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
            if stream.write_all(req.as_bytes()).is_ok() {
                let mut buf = [0u8; 256];
                if let Ok(n) = stream.read(&mut buf) {
                    let resp = String::from_utf8_lossy(&buf[..n]);
                    if resp.starts_with("HTTP/1.1 200") || resp.starts_with("HTTP/1.0 200") {
                        return Ok(());
                    }
                }
            }
        }
        thread::sleep(Duration::from_millis(100));
    }
    Err(format!(
        "Timed out waiting for Cyber-Lab backend on http://{}:{}",
        connect_host, port
    ))
}

fn find_app_mode_browser() -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    for env_key in ["ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"] {
        if let Ok(base) = env::var(env_key) {
            let b = PathBuf::from(base);
            candidates.push(b.join("Microsoft").join("Edge").join("Application").join("msedge.exe"));
            candidates.push(b.join("Google").join("Chrome").join("Application").join("chrome.exe"));
            candidates.push(b.join("BraveSoftware").join("Brave-Browser").join("Application").join("brave.exe"));
        }
    }
    candidates.into_iter().find(|p| p.is_file())
}

fn tail_file(path: &Path, max_chars: usize) -> String {
    match fs::read_to_string(path) {
        Ok(content) => {
            let trimmed = content.trim();
            if trimmed.len() <= max_chars {
                trimmed.to_string()
            } else {
                trimmed[trimmed.len() - max_chars..].to_string()
            }
        }
        Err(_) => String::new(),
    }
}

fn main() {
    let args = parse_args();
    if args.show_version {
        win32::show_info(
            "Cyber-Lab",
            &format!("Cyber-Lab {} (Native Windows x64)\nFlyover Studio Tech (FS-Tech)\nhttps://fs-tech.io", APP_VERSION),
        );
        return;
    }
    if args.show_help {
        win32::show_info(
            "Cyber-Lab Usage",
            "CyberLab.exe [--port 5050] [--host 127.0.0.1] [--server] [--portable] [--version]",
        );
        return;
    }

    let exe_path = match env::current_exe() {
        Ok(p) => p,
        Err(e) => {
            win32::show_error("Cyber-Lab Startup Error", &format!("Unable to resolve executable path: {}", e));
            return;
        }
    };
    let install_root = exe_path.parent().unwrap_or_else(|| Path::new(".")).to_path_buf();
    let app_root = install_root.join("app");
    let server_script = app_root.join("inventory").join("app").join("windows_server.py");
    if !server_script.is_file() {
        win32::show_error(
            "Cyber-Lab Installation Incomplete",
            &format!("Missing server entrypoint:\n{}\n\nPlease reinstall Cyber-Lab.", server_script.display()),
        );
        return;
    }

    let data_dir = resolve_data_dir(&install_root, args.portable);
    let logs_dir = data_dir.join("logs");
    let _ = fs::create_dir_all(&logs_dir);
    let log_path = logs_dir.join("server.log");

    let preferred_port = args.port.unwrap_or(DEFAULT_PORT);
    let port = pick_available_port(&args.host, preferred_port, !args.server_only);
    let connect_host = if args.host == "0.0.0.0" || args.host == "::" || args.host.is_empty() {
        "127.0.0.1"
    } else {
        args.host.as_str()
    };
    let url = format!("http://{}:{}", connect_host, port);

    let python_exe = find_python_exe(&install_root);
    let mut cmd = Command::new(&python_exe);
    cmd.arg("-u")
        .arg(&server_script)
        .arg("--host")
        .arg(&args.host)
        .arg("--port")
        .arg(port.to_string())
        .current_dir(&app_root)
        .env("REPO_ROOT", &app_root)
        .env("CYBER_LAB_DATA_DIR", &data_dir)
        .env("CYBER_LAB_INVENTORY_DIR", data_dir.join("inventory"))
        .env("CYBER_LAB_DB_PATH", data_dir.join("inventory").join("inventory.db"))
        .env("CYBER_LAB_ARTIFACTS_DIR", data_dir.join("artifacts"))
        .env("CYBER_LAB_EDU_ROOT", data_dir.join("artifacts").join("edu"))
        .env("CYBER_LAB_OTA_DIR", data_dir.join("ota"))
        .env("CYBER_LAB_AUTO_PORT", "0")
        .env("PYTHONUTF8", "1")
        .env("PYTHONDONTWRITEBYTECODE", "1");

    if let Ok(log_file) = OpenOptions::new().create(true).write(true).truncate(true).open(&log_path) {
        if let Ok(err_file) = log_file.try_clone() {
            cmd.stdout(Stdio::from(log_file)).stderr(Stdio::from(err_file));
        }
    } else {
        cmd.stdout(Stdio::null()).stderr(Stdio::null());
    }

    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(win32::CREATE_NO_WINDOW);
    }

    let mut server_child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => {
            win32::show_error(
                "Cyber-Lab Runtime Error",
                &format!(
                    "Failed to launch embedded Python runtime:\n{}\n\nError: {}",
                    python_exe.display(),
                    e
                ),
            );
            return;
        }
    };

    let job = win32::KillOnCloseJob::new();
    if let Some(ref j) = job {
        j.assign(&server_child);
    }

    if let Err(err) = wait_for_health(connect_host, port, &mut server_child, Duration::from_secs(20)) {
        let log_tail = tail_file(&log_path, 900);
        let detail = if log_tail.is_empty() {
            err
        } else {
            format!("{}\n\nRecent server log ({}):\n{}", err, log_path.display(), log_tail)
        };
        let _ = server_child.kill();
        win32::show_error("Cyber-Lab Startup Error", &detail);
        return;
    }

    if args.server_only {
        let _ = server_child.wait();
        return;
    }

    if let Some(browser) = find_app_mode_browser() {
        let profile_dir = data_dir.join("WebProfile");
        let _ = fs::create_dir_all(&profile_dir);
        let mut ui = Command::new(&browser);
        ui.arg(format!("--app={}", url))
            .arg(format!("--user-data-dir={}", profile_dir.display()))
            .arg("--window-size=1440,920")
            .arg("--class=CyberLab")
            .arg("--no-first-run")
            .arg("--no-default-browser-check");
        match ui.spawn() {
            Ok(mut ui_child) => {
                let _ = ui_child.wait();
                let _ = server_child.kill();
                let _ = server_child.wait();
            }
            Err(_) => {
                win32::open_url_default_browser(&url);
                let _ = server_child.wait();
            }
        }
    } else {
        win32::open_url_default_browser(&url);
        let _ = server_child.wait();
    }
}
