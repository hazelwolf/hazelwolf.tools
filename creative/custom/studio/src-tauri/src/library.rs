//! The library on disk. A project is a folder; a generation is an image plus a JSON sidecar with the same id.
//! New generations land in `Unsorted` unless a project is chosen. Deleting moves files into `.trash/`.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

pub const UNSORTED: &str = "Unsorted";
pub const TRASH: &str = ".trash";
const IMAGE_EXTS: [&str; 4] = ["png", "jpg", "jpeg", "webp"];

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct Meta {
    pub id: String,
    pub prompt: String,
    pub workflow: String,
    /// Menu workflow id (catalog), e.g. `text-to-image`. Empty for images made before the catalog existed.
    #[serde(default)]
    pub task: String,
    #[serde(default)]
    pub params: Map<String, Value>,
    pub created: String,
    #[serde(default)]
    pub seconds: f64,
    #[serde(default)]
    pub favorite: bool,
    /// Image file name inside the project folder.
    pub file: String,
    #[serde(default)]
    pub width: u32,
    #[serde(default)]
    pub height: u32,
    #[serde(default)]
    pub prompt_id: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Generation {
    #[serde(flatten)]
    pub meta: Meta,
    pub project: String,
    /// Path relative to the library root, for the `studio://` scheme.
    pub url_path: String,
    pub path: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Project {
    pub name: String,
    pub count: usize,
    pub path: String,
}

pub struct Library {
    pub root: PathBuf,
}

pub fn check_project_name(name: &str) -> Result<String, String> {
    let name = name.trim();
    let bad = name.is_empty()
        || name.len() > 80
        || name.starts_with('.')
        || name.chars().any(|c| matches!(c, '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|') || c.is_control());
    if bad {
        Err("project names can't be empty, start with '.', or contain / \\ : * ? \" < > |".into())
    } else {
        Ok(name.to_string())
    }
}

/// Image size from a PNG or JPEG header, without decoding.
pub fn image_size(bytes: &[u8]) -> (u32, u32) {
    if bytes.len() > 24 && bytes.starts_with(b"\x89PNG") {
        let w = u32::from_be_bytes(bytes[16..20].try_into().unwrap());
        let h = u32::from_be_bytes(bytes[20..24].try_into().unwrap());
        return (w, h);
    }
    if bytes.starts_with(&[0xFF, 0xD8]) {
        let mut i = 2;
        while i + 9 < bytes.len() {
            if bytes[i] != 0xFF {
                i += 1;
                continue;
            }
            let marker = bytes[i + 1];
            let len = u16::from_be_bytes([bytes[i + 2], bytes[i + 3]]) as usize;
            if (0xC0..=0xCF).contains(&marker) && ![0xC4, 0xC8, 0xCC].contains(&marker) {
                let h = u16::from_be_bytes([bytes[i + 5], bytes[i + 6]]) as u32;
                let w = u16::from_be_bytes([bytes[i + 7], bytes[i + 8]]) as u32;
                return (w, h);
            }
            i += 2 + len;
        }
    }
    (0, 0)
}

pub fn new_id() -> String {
    let now = chrono::Local::now().format("%Y%m%d-%H%M%S");
    let suffix: u32 = rand::random::<u32>() & 0xFFFF;
    format!("{now}-{suffix:04x}")
}

impl Library {
    pub fn new(root: PathBuf) -> Library {
        Library { root }
    }

    fn ensure(&self) -> Result<(), String> {
        fs::create_dir_all(self.root.join(UNSORTED)).map_err(|e| format!("can't create the library: {e}"))
    }

    fn project_dir(&self, name: &str) -> Result<PathBuf, String> {
        let name = check_project_name(name)?;
        Ok(self.root.join(name))
    }

    pub fn projects(&self) -> Result<Vec<Project>, String> {
        self.ensure()?;
        let mut out: Vec<Project> = fs::read_dir(&self.root)
            .map_err(|e| e.to_string())?
            .flatten()
            .filter(|e| e.path().is_dir())
            .filter_map(|e| e.file_name().into_string().ok())
            .filter(|n| !n.starts_with('.'))
            .map(|name| {
                let dir = self.root.join(&name);
                Project { count: Self::sidecars(&dir).len(), path: dir.display().to_string(), name }
            })
            .collect();
        out.sort_by(|a, b| (a.name != UNSORTED).cmp(&(b.name != UNSORTED)).then(a.name.to_lowercase().cmp(&b.name.to_lowercase())));
        Ok(out)
    }

    pub fn create_project(&self, name: &str) -> Result<Project, String> {
        self.ensure()?;
        let dir = self.project_dir(name)?;
        if dir.exists() {
            return Err(format!("a project named '{}' already exists", name.trim()));
        }
        fs::create_dir(&dir).map_err(|e| e.to_string())?;
        Ok(Project { name: name.trim().into(), count: 0, path: dir.display().to_string() })
    }

    pub fn rename_project(&self, from: &str, to: &str) -> Result<(), String> {
        if from == UNSORTED {
            return Err("Unsorted can't be renamed".into());
        }
        let (a, b) = (self.project_dir(from)?, self.project_dir(to)?);
        if !a.is_dir() {
            return Err(format!("no project named '{from}'"));
        }
        if b.exists() {
            return Err(format!("a project named '{}' already exists", to.trim()));
        }
        fs::rename(a, b).map_err(|e| e.to_string())
    }

    /// Only empty projects can be deleted, so no image is ever lost this way.
    pub fn delete_project(&self, name: &str) -> Result<(), String> {
        if name == UNSORTED {
            return Err("Unsorted can't be deleted".into());
        }
        let dir = self.project_dir(name)?;
        // Any entry counts, not just sidecars: an image whose sidecar was never written, or a file the user put
        // there, must not be erased. remove_dir refuses a non-empty folder too, in case one appears meanwhile.
        let empty = fs::read_dir(&dir).map_err(|e| e.to_string())?.next().is_none();
        if !empty {
            return Err("move or delete what's in it first; only empty projects can be deleted".into());
        }
        fs::remove_dir(dir).map_err(|e| e.to_string())
    }

    fn sidecars(dir: &Path) -> Vec<PathBuf> {
        fs::read_dir(dir)
            .map(|rd| rd.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "json")).collect())
            .unwrap_or_default()
    }

    fn read_meta(path: &Path) -> Option<Meta> {
        serde_json::from_str(&fs::read_to_string(path).ok()?).ok()
    }

    fn to_generation(&self, project: &str, meta: Meta) -> Generation {
        let path = self.root.join(project).join(&meta.file);
        Generation {
            url_path: format!("{project}/{}", meta.file),
            path: path.display().to_string(),
            project: project.into(),
            meta,
        }
    }

    /// Generations of one project, or of all projects when `project` is None. Newest first.
    pub fn generations(&self, project: Option<&str>) -> Result<Vec<Generation>, String> {
        let names: Vec<String> = match project {
            Some(p) => vec![check_project_name(p)?],
            None => self.projects()?.into_iter().map(|p| p.name).collect(),
        };
        let mut out = Vec::new();
        for name in names {
            for side in Self::sidecars(&self.root.join(&name)) {
                if let Some(meta) = Self::read_meta(&side) {
                    if self.root.join(&name).join(&meta.file).is_file() {
                        out.push(self.to_generation(&name, meta));
                    }
                }
            }
        }
        out.sort_by(|a, b| b.meta.created.cmp(&a.meta.created).then(b.meta.id.cmp(&a.meta.id)));
        Ok(out)
    }

    /// Find a generation by id in any project.
    pub fn find(&self, id: &str) -> Result<(String, Meta), String> {
        if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
            return Err(format!("bad generation id '{id}'"));
        }
        for p in self.projects()? {
            if let Some(meta) = Self::read_meta(&self.root.join(&p.name).join(format!("{id}.json"))) {
                return Ok((p.name, meta));
            }
        }
        Err(format!("no generation '{id}'"))
    }

    /// Save a new generation. Files are created with `create_new`, so nothing is ever overwritten.
    pub fn save(&self, project: &str, mut meta: Meta, bytes: &[u8], ext: &str) -> Result<Generation, String> {
        self.ensure()?;
        let dir = self.project_dir(project)?;
        fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let ext = if IMAGE_EXTS.contains(&ext) { ext } else { "png" };
        let (w, h) = image_size(bytes);
        meta.width = w;
        meta.height = h;
        for _ in 0..20 {
            meta.id = new_id();
            meta.file = format!("{}.{ext}", meta.id);
            let file = match fs::OpenOptions::new().write(true).create_new(true).open(dir.join(&meta.file)) {
                Ok(f) => f,
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e.to_string()),
            };
            let mut file = file;
            file.write_all(bytes).map_err(|e| e.to_string())?;
            self.write_meta(&dir, &meta)?;
            return Ok(self.to_generation(project.trim(), meta));
        }
        Err("could not reserve a file name".into())
    }

    fn write_meta(&self, dir: &Path, meta: &Meta) -> Result<(), String> {
        let text = serde_json::to_string_pretty(meta).map_err(|e| e.to_string())?;
        fs::write(dir.join(format!("{}.json", meta.id)), text + "\n").map_err(|e| e.to_string())
    }

    fn move_files(&self, from: &Path, to: &Path, meta: &Meta) -> Result<(), String> {
        fs::create_dir_all(to).map_err(|e| e.to_string())?;
        let side = format!("{}.json", meta.id);
        for name in [&meta.file, &side] {
            if to.join(name).exists() {
                return Err(format!("{name} already exists in {}", to.display()));
            }
        }
        fs::rename(from.join(&meta.file), to.join(&meta.file)).map_err(|e| e.to_string())?;
        fs::rename(from.join(&side), to.join(&side)).map_err(|e| e.to_string())
    }

    pub fn move_to(&self, ids: &[String], project: &str) -> Result<usize, String> {
        let target = self.project_dir(project)?;
        if !target.is_dir() {
            return Err(format!("no project named '{project}'"));
        }
        let mut moved = 0;
        for id in ids {
            let (from, meta) = self.find(id)?;
            if self.root.join(&from) == target {
                continue;
            }
            self.move_files(&self.root.join(&from), &target, &meta)?;
            moved += 1;
        }
        Ok(moved)
    }

    pub fn trash(&self, ids: &[String]) -> Result<usize, String> {
        let bin = self.root.join(TRASH);
        for id in ids {
            let (from, meta) = self.find(id)?;
            self.move_files(&self.root.join(&from), &bin, &meta)?;
        }
        Ok(ids.len())
    }

    /// Move generations back out of `.trash/` into a project (undo for `trash`).
    pub fn restore(&self, ids: &[String], project: &str) -> Result<usize, String> {
        let target = self.project_dir(project)?;
        let bin = self.root.join(TRASH);
        for id in ids {
            if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
                return Err(format!("bad generation id '{id}'"));
            }
            let meta = Self::read_meta(&bin.join(format!("{id}.json"))).ok_or_else(|| format!("'{id}' is not in the trash"))?;
            self.move_files(&bin, &target, &meta)?;
        }
        Ok(ids.len())
    }

    pub fn set_favorite(&self, id: &str, favorite: bool) -> Result<Generation, String> {
        let (project, mut meta) = self.find(id)?;
        meta.favorite = favorite;
        self.write_meta(&self.root.join(&project), &meta)?;
        Ok(self.to_generation(&project, meta))
    }

    /// Resolve a `studio://` path to a file inside the library, refusing anything outside it.
    pub fn resolve(&self, rel: &str) -> Option<PathBuf> {
        let root = self.root.canonicalize().ok()?;
        let path = root.join(rel).canonicalize().ok()?;
        (path.starts_with(&root) && path.is_file()).then_some(path)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const PNG_1X2: &[u8] = &[
        0x89, b'P', b'N', b'G', 13, 10, 26, 10, 0, 0, 0, 13, b'I', b'H', b'D', b'R', 0, 0, 0, 1, 0, 0, 0, 2, 8, 6, 0, 0, 0,
    ];

    fn lib() -> (tempfile::TempDir, Library) {
        let dir = tempfile::tempdir().unwrap();
        let lib = Library::new(dir.path().join("library"));
        (dir, lib)
    }

    fn meta(prompt: &str) -> Meta {
        Meta { prompt: prompt.into(), workflow: "wf".into(), created: chrono::Local::now().to_rfc3339(), ..Default::default() }
    }

    #[test]
    fn save_list_move_trash() {
        let (_d, lib) = lib();
        let g = lib.save(UNSORTED, meta("a fox"), PNG_1X2, "png").unwrap();
        assert_eq!((g.meta.width, g.meta.height), (1, 2));
        lib.create_project("Client A").unwrap();
        assert_eq!(lib.generations(None).unwrap().len(), 1);

        assert_eq!(lib.move_to(&[g.meta.id.clone()], "Client A").unwrap(), 1);
        assert!(lib.generations(Some(UNSORTED)).unwrap().is_empty());
        let moved = lib.generations(Some("Client A")).unwrap();
        assert_eq!(moved[0].meta.prompt, "a fox");
        assert_eq!(moved[0].url_path, format!("Client A/{}", g.meta.file));

        let fav = lib.set_favorite(&g.meta.id, true).unwrap();
        assert!(fav.meta.favorite);

        lib.trash(&[g.meta.id.clone()]).unwrap();
        assert!(lib.generations(None).unwrap().is_empty());
        assert!(lib.root.join(TRASH).join(&g.meta.file).is_file());

        lib.restore(&[g.meta.id.clone()], "Client A").unwrap();
        assert_eq!(lib.generations(Some("Client A")).unwrap().len(), 1);
        assert!(lib.restore(&[g.meta.id.clone()], "Client A").is_err());
    }

    #[test]
    fn projects_sorted_with_unsorted_first_and_counts() {
        let (_d, lib) = lib();
        lib.create_project("beta").unwrap();
        lib.create_project("Alpha").unwrap();
        lib.save("beta", meta("x"), PNG_1X2, "png").unwrap();
        let names: Vec<(String, usize)> = lib.projects().unwrap().into_iter().map(|p| (p.name, p.count)).collect();
        assert_eq!(names, [("Unsorted".into(), 0), ("Alpha".into(), 0), ("beta".into(), 1)]);
        assert!(lib.create_project("Alpha").is_err());
    }

    #[test]
    fn delete_only_empty_projects_and_rename() {
        let (_d, lib) = lib();
        lib.create_project("p").unwrap();
        lib.save("p", meta("x"), PNG_1X2, "png").unwrap();
        assert!(lib.delete_project("p").is_err());
        assert!(lib.delete_project(UNSORTED).is_err());
        lib.rename_project("p", "q").unwrap();
        assert_eq!(lib.generations(Some("q")).unwrap().len(), 1);
        lib.create_project("empty").unwrap();
        lib.delete_project("empty").unwrap();

        // No sidecars, but an image without one and a user file: both must survive.
        lib.create_project("loose").unwrap();
        let loose = lib.root.join("loose");
        fs::write(loose.join("orphan.png"), PNG_1X2).unwrap();
        assert!(lib.delete_project("loose").is_err());
        fs::remove_file(loose.join("orphan.png")).unwrap();
        fs::create_dir(loose.join("refs")).unwrap();
        assert!(lib.delete_project("loose").is_err());
        assert!(loose.join("refs").is_dir());
    }

    #[test]
    fn bad_names_and_paths_are_refused() {
        let (_d, lib) = lib();
        for bad in ["", "../x", ".hidden", "a/b", "a:b"] {
            assert!(lib.create_project(bad).is_err(), "{bad}");
        }
        lib.save(UNSORTED, meta("x"), PNG_1X2, "png").unwrap();
        assert!(lib.resolve("../library/Unsorted").is_none());
        assert!(lib.resolve("../../etc/passwd").is_none());
        let g = &lib.generations(None).unwrap()[0];
        assert!(lib.resolve(&g.url_path).is_some());
        assert!(lib.find("../x").is_err());
    }

    #[test]
    fn ids_are_unique() {
        let (_d, lib) = lib();
        let ids: std::collections::HashSet<String> =
            (0..30).map(|_| lib.save(UNSORTED, meta("x"), PNG_1X2, "png").unwrap().meta.id).collect();
        assert_eq!(ids.len(), 30);
    }
}
