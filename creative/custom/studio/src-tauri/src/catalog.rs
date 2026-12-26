//! The menu: sections (top-level items, e.g. Creative) hold workflows (sub-items, e.g. Text to image), and each
//! workflow lists the models tested for it. A model is a ComfyUI workflow file. The catalog lives in
//! `creative/custom/studio/catalog.json`; without it every image workflow file is offered under one item.

use crate::workflow::Summary;
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Model {
    pub file: String,
    pub name: String,
    #[serde(default)]
    pub note: String,
    #[serde(default)]
    pub license: String,
    #[serde(default)]
    pub restricted: bool,
    #[serde(default)]
    pub default: bool,
    /// Filled in at load time: the file exists, parses and saves images.
    #[serde(default)]
    pub available: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub problem: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Workflow {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub icon: String,
    #[serde(default)]
    pub description: String,
    /// "ready" (default) or "planned".
    #[serde(default = "ready")]
    pub status: String,
    pub models: Vec<Model>,
    #[serde(default)]
    pub available: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Section {
    pub id: String,
    pub name: String,
    pub workflows: Vec<Workflow>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Catalog {
    pub sections: Vec<Section>,
}

fn ready() -> String {
    "ready".into()
}

fn pretty(file: &str) -> String {
    file.split('_')
        .map(|w| {
            let mut c = w.chars();
            c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
        })
        .collect::<Vec<_>>()
        .join(" ")
}

/// Everything that saves images, as one "Text to image" item. Used when there is no catalog file.
fn fallback(summaries: &[Summary]) -> Catalog {
    let models = summaries
        .iter()
        .filter(|s| s.makes_images)
        .map(|s| Model {
            file: s.name.clone(),
            name: pretty(&s.name),
            note: s.description.clone(),
            license: String::new(),
            restricted: s.description.to_lowercase().contains("non-commercial"),
            default: false,
            available: false,
            problem: None,
        })
        .collect();
    Catalog {
        sections: vec![Section {
            id: "creative".into(),
            name: "Creative".into(),
            workflows: vec![Workflow {
                id: "text-to-image".into(),
                name: "Text to image".into(),
                icon: "✦".into(),
                description: "All image workflows found (no catalog.json).".into(),
                status: ready(),
                models,
                available: false,
            }],
        }],
    }
}

pub fn load(path: &Path, summaries: &[Summary]) -> Result<Catalog, String> {
    let mut catalog = match std::fs::read_to_string(path) {
        Ok(text) => serde_json::from_str::<Catalog>(&text).map_err(|e| format!("{}: {e}", path.display()))?,
        Err(_) => fallback(summaries),
    };
    annotate(&mut catalog, summaries);
    Ok(catalog)
}

pub fn annotate(catalog: &mut Catalog, summaries: &[Summary]) {
    for wf in catalog.sections.iter_mut().flat_map(|s| s.workflows.iter_mut()) {
        for m in wf.models.iter_mut() {
            let found = summaries.iter().find(|s| s.name == m.file);
            m.problem = match found {
                None => Some(format!("{}.json is not in the workflows folder yet", m.file)),
                Some(s) if s.error.is_some() => s.error.clone(),
                Some(s) if !s.makes_images => Some(format!("{} does not save images", m.file)),
                Some(_) => None,
            };
            m.available = m.problem.is_none();
        }
        if !wf.models.iter().any(|m| m.default && m.available) {
            if let Some(first) = wf.models.iter_mut().find(|m| m.available) {
                first.default = true;
            }
        }
        wf.available = wf.status != "planned" && wf.models.iter().any(|m| m.available);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn summary(name: &str, images: bool, error: Option<&str>) -> Summary {
        Summary {
            name: name.into(),
            description: String::new(),
            params: vec![],
            makes_images: images,
            error: error.map(String::from),
        }
    }

    #[test]
    fn marks_available_models_and_workflows() {
        let mut cat: Catalog = serde_json::from_str(
            r#"{"sections":[{"id":"creative","name":"Creative","workflows":[
                {"id":"t2i","name":"Text to image","models":[{"file":"a","name":"A"},{"file":"b","name":"B","default":true}]},
                {"id":"edit","name":"Edit","status":"planned","models":[{"file":"a","name":"A"}]},
                {"id":"gone","name":"Gone","models":[{"file":"missing","name":"M"},{"file":"vid","name":"V"}]}
            ]}]}"#,
        )
        .unwrap();
        annotate(&mut cat, &[summary("a", true, None), summary("b", true, Some("broken")), summary("vid", false, None)]);
        let w = &cat.sections[0].workflows;
        assert!(w[0].available);
        assert!(w[0].models[0].available && w[0].models[0].default, "default moves to the first available model");
        assert_eq!(w[0].models[1].problem.as_deref(), Some("broken"));
        assert!(!w[1].available, "planned stays unavailable");
        assert!(!w[2].available);
        assert!(w[2].models[0].problem.as_ref().unwrap().contains("not in the workflows folder"));
        assert!(w[2].models[1].problem.as_ref().unwrap().contains("does not save images"));
    }

    #[test]
    fn fallback_lists_image_workflows() {
        let cat = load(Path::new("/nonexistent/catalog.json"), &[summary("z_image", true, None), summary("vid", false, None)]).unwrap();
        let models = &cat.sections[0].workflows[0].models;
        assert_eq!(models.len(), 1);
        assert_eq!(models[0].name, "Z Image");
        assert!(models[0].default);
    }

    #[test]
    fn repo_catalog_matches_repo_workflows() {
        let here = Path::new(env!("CARGO_MANIFEST_DIR"));
        let dir = here.join("../../../os/creative-workflows/workflows/api");
        if !dir.is_dir() {
            return;
        }
        let cat = load(&here.join("../catalog.json"), &crate::workflow::list(&dir)).unwrap();
        let t2i = cat.sections[0].workflows.iter().find(|w| w.id == "text-to-image").unwrap();
        assert!(t2i.available);
        assert!(t2i.models.iter().all(|m| m.available), "{:?}", t2i.models);
        assert_eq!(t2i.models.iter().filter(|m| m.default).count(), 1);
        // Planned workflows too: a misnamed file would only show up once someone turns the workflow on.
        for w in cat.sections.iter().flat_map(|s| &s.workflows) {
            for m in &w.models {
                assert!(dir.join(format!("{}.json", m.file)).is_file(), "{}: no workflow file {}", w.id, m.file);
            }
        }
    }
}
