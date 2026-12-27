use std::env;
use std::path::{Path, PathBuf};
use std::process::Command;

fn find_tool(names: &[&str]) -> Option<PathBuf> {
    let extra_dirs = [
        "/opt/homebrew/opt/llvm/bin",
        "/usr/local/opt/llvm/bin",
        "/usr/bin",
    ];
    for name in names {
        for dir in &extra_dirs {
            let candidate = Path::new(dir).join(name);
            if candidate.is_file() {
                return Some(candidate);
            }
        }
        if let Ok(path_var) = env::var("PATH") {
            for dir in env::split_paths(&path_var) {
                let candidate = dir.join(name);
                if candidate.is_file() {
                    return Some(candidate);
                }
            }
        }
    }
    None
}

fn main() {
    println!("cargo:rerun-if-changed=cyberlab.rc");
    println!("cargo:rerun-if-changed=../../.generated/AppIcon.ico");

    let target_os = env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    if target_os != "windows" {
        return;
    }

    let manifest_dir = PathBuf::from(env::var("CARGO_MANIFEST_DIR").unwrap());
    let out_dir = PathBuf::from(env::var("OUT_DIR").unwrap());
    let rc_file = manifest_dir.join("cyberlab.rc");
    let res_file = out_dir.join("cyberlab.res");

    let rc_bin = find_tool(&["llvm-rc", "rc.exe", "x86_64-w64-mingw32-windres"])
        .expect("Windows resource compiler (llvm-rc or rc.exe) not found");

    let status = if rc_bin.file_name().and_then(|s| s.to_str()).unwrap_or("").contains("windres") {
        Command::new(&rc_bin)
            .current_dir(&manifest_dir)
            .args([
                rc_file.to_str().unwrap(),
                "-O",
                "coff",
                "-o",
                res_file.to_str().unwrap(),
            ])
            .status()
            .expect("Failed to execute windres")
    } else {
        Command::new(&rc_bin)
            .current_dir(&manifest_dir)
            .args([
                "/C",
                "65001",
                "/FO",
                res_file.to_str().unwrap(),
                "--",
                "cyberlab.rc",
            ])
            .status()
            .expect("Failed to execute llvm-rc/rc.exe")
    };

    assert!(status.success(), "Resource compilation failed for cyberlab.rc");
    println!("cargo:rustc-link-arg={}", res_file.display());
}
