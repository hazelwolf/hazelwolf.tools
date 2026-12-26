//! Paths and settings. The workspace root is the nearest folder holding `INSTRUCTIONS.md`; its `.env` is
//! loaded first, then an optional `creative/custom/studio/.env` override. Relative paths resolve against the root.

use std::env;
use std::path::{Path, PathBuf};

const TOOL_REL: &str = "creative/custom/studio";
const COMFY_DIR_REL: &str = "creative/os/creative-workflows";

#[derive(Debug, Clone)]
pub struct Config {
    pub root: PathBuf,
    pub comfy_url: String,
    pub workflows_dir: PathBuf,
    pub library_dir: PathBuf,
    pub catalog: PathBuf,
}

fn find_root(start: &Path) -> Option<PathBuf> {
    start.ancestors().find(|p| p.join("INSTRUCTIONS.md").is_file()).map(Path::to_path_buf)
}

fn workspace_root() -> PathBuf {
    let mut starts: Vec<PathBuf> = Vec::new();
    if let Ok(dir) = env::var("STUDIO_ROOT") {
        starts.push(PathBuf::from(dir));
    }
    if let Ok(exe) = env::current_exe() {
        starts.push(exe);
    }
    if let Ok(cwd) = env::current_dir() {
        starts.push(cwd);
    }
    starts.push(PathBuf::from(env!("CARGO_MANIFEST_DIR")));
    starts
        .iter()
        .find_map(|s| find_root(s))
        .unwrap_or_else(|| env::current_dir().unwrap_or_default())
}

fn var(names: &[&str]) -> Option<String> {
    names.iter().find_map(|n| env::var(n).ok().filter(|v| !v.trim().is_empty()))
}

fn resolve(root: &Path, value: &str) -> PathBuf {
    let path = if let Some(rest) = value.strip_prefix("~/") {
        PathBuf::from(env::var("HOME").unwrap_or_default()).join(rest)
    } else {
        PathBuf::from(value)
    };
    if path.is_absolute() {
        path
    } else {
        root.join(path)
    }
}

impl Config {
    pub fn load() -> Config {
        let root = workspace_root();
        let _ = dotenvy::from_path(root.join(".env"));
        if let Ok(iter) = dotenvy::from_path_iter(root.join(TOOL_REL).join(".env")) {
            for (key, value) in iter.flatten() {
                env::set_var(key, value);
            }
        }
        let comfy_url = var(&["STUDIO_COMFY_URL", "COMFYFLOW_COMFY_URL"])
            .unwrap_or_else(|| "http://127.0.0.1:8188".into())
            .trim_end_matches('/')
            .to_string();
        let comfy_dir = resolve(&root, &var(&["COMFYFLOW_COMFY_DIR"]).unwrap_or_else(|| COMFY_DIR_REL.into()));
        let workflows_dir = var(&["STUDIO_WORKFLOWS_DIR", "COMFYFLOW_WORKFLOWS_DIR"])
            .map(|v| resolve(&root, &v))
            .unwrap_or_else(|| comfy_dir.join("workflows").join("api"));
        let library_dir = var(&["STUDIO_LIBRARY_DIR"])
            .map(|v| resolve(&root, &v))
            .unwrap_or_else(|| root.join(TOOL_REL).join("library"));
        let catalog = var(&["STUDIO_CATALOG"])
            .map(|v| resolve(&root, &v))
            .unwrap_or_else(|| root.join(TOOL_REL).join("catalog.json"));
        Config { root, comfy_url, workflows_dir, library_dir, catalog }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn relative_paths_resolve_against_root() {
        let root = Path::new("/ws");
        assert_eq!(resolve(root, "a/b"), PathBuf::from("/ws/a/b"));
        assert_eq!(resolve(root, "/abs"), PathBuf::from("/abs"));
    }

    #[test]
    fn finds_root_by_marker() {
        let dir = tempfile::tempdir().unwrap();
        std::fs::write(dir.path().join("INSTRUCTIONS.md"), "").unwrap();
        let deep = dir.path().join("x/y");
        std::fs::create_dir_all(&deep).unwrap();
        assert_eq!(find_root(&deep).unwrap(), dir.path());
    }
}
