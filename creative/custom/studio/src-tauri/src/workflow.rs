//! Workflow files: load API-format JSON, find the parameters exposed by nodes titled `@name`, apply values.
//! Same rules as comfyflow's `workflows.py`. No network.

use rand::Rng;
use serde::Serialize;
use serde_json::{Map, Value};
use std::path::{Path, PathBuf};

pub const META_KEY: &str = "_comfyflow";
const SEED_INPUTS: [&str; 2] = ["seed", "noise_seed"];
const FILE_INPUTS: [(&str, &str); 3] = [("LoadImage", "image"), ("LoadAudio", "audio"), ("LoadVideo", "video")];

#[derive(Debug, Clone, Serialize)]
pub struct Param {
    pub name: String,
    /// string | integer | number | boolean | file
    #[serde(rename = "type")]
    pub kind: String,
    pub default: Value,
    pub node_id: String,
    pub class_type: String,
    pub input: String,
    pub description: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct Summary {
    pub name: String,
    pub description: String,
    pub params: Vec<Param>,
    /// True when the graph saves or previews images (the app lists only these).
    pub makes_images: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

pub fn makes_images(wf: &Workflow) -> bool {
    wf.graph.values().filter_map(|n| n["class_type"].as_str()).any(|c| c.starts_with("SaveImage") || c == "PreviewImage")
}

pub struct Workflow {
    pub graph: Map<String, Value>,
    pub meta: Map<String, Value>,
}

pub fn slug(text: &str) -> String {
    let mut out = String::new();
    let mut gap = false;
    for c in text.to_lowercase().chars() {
        if c.is_ascii_alphanumeric() {
            if gap && !out.is_empty() {
                out.push('_');
            }
            out.push(c);
            gap = false;
        } else {
            gap = true;
        }
    }
    out
}

pub fn is_link(value: &Value) -> bool {
    matches!(value, Value::Array(a) if a.len() == 2 && a[0].is_string() && a[1].is_u64())
}

fn kind_of(value: &Value) -> &'static str {
    match value {
        Value::Bool(_) => "boolean",
        Value::Number(n) if n.is_i64() || n.is_u64() => "integer",
        Value::Number(_) => "number",
        _ => "string",
    }
}

pub fn check_name(name: &str) -> Result<(), String> {
    let ok = !name.is_empty()
        && name.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
        && name.chars().all(|c| c.is_ascii_alphanumeric() || "_.-".contains(c));
    if ok {
        Ok(())
    } else {
        Err("workflow name may use letters, digits, '_', '-' and '.' only".into())
    }
}

pub fn load(dir: &Path, name: &str) -> Result<Workflow, String> {
    check_name(name)?;
    let path = dir.join(format!("{name}.json"));
    let text = std::fs::read_to_string(&path).map_err(|_| format!("workflow '{name}' not found in {}", dir.display()))?;
    let data: Value = serde_json::from_str(&text).map_err(|e| format!("{name}.json is not valid JSON: {e}"))?;
    parse(data).ok_or_else(|| format!("{name}.json is not ComfyUI API format (Workflow > Export (API) in ComfyUI)"))
}

pub fn parse(data: Value) -> Option<Workflow> {
    let Value::Object(mut obj) = data else { return None };
    let meta = match obj.remove(META_KEY) {
        Some(Value::Object(m)) => m,
        _ => Map::new(),
    };
    let api = !obj.is_empty() && obj.values().all(|v| v.get("class_type").is_some_and(Value::is_string));
    api.then_some(Workflow { graph: obj, meta })
}

fn title(node: &Value) -> &str {
    node.pointer("/_meta/title").and_then(Value::as_str).unwrap_or("")
}

/// Parameters exposed by nodes titled `@name`, in file order.
pub fn discover(wf: &Workflow) -> Result<Vec<Param>, String> {
    let docs = wf.meta.get("params").and_then(Value::as_object);
    let mut found: Vec<Param> = Vec::new();
    for (node_id, node) in &wf.graph {
        let t = title(node);
        let Some(rest) = t.strip_prefix('@') else { continue };
        let base = slug(rest);
        if base.is_empty() {
            continue;
        }
        let class_type = node["class_type"].as_str().unwrap_or("").to_string();
        let Some(inputs) = node.get("inputs").and_then(Value::as_object) else { continue };
        let literals: Vec<(&String, &Value)> = inputs.iter().filter(|(_, v)| !is_link(v)).collect();
        for (key, value) in &literals {
            let name = if literals.len() > 1 { format!("{base}.{key}") } else { base.clone() };
            if found.iter().any(|p| p.name == name) {
                return Err(format!("two nodes expose the parameter '{name}'; node titles must be unique"));
            }
            let is_file = FILE_INPUTS.iter().any(|(c, k)| *c == class_type && k == key);
            found.push(Param {
                kind: if is_file { "file".into() } else { kind_of(value).into() },
                default: (*value).clone(),
                node_id: node_id.clone(),
                class_type: class_type.clone(),
                input: (*key).clone(),
                description: docs.and_then(|d| d.get(&name)).and_then(Value::as_str).unwrap_or("").into(),
                name,
            });
        }
    }
    Ok(found)
}

pub fn summary(dir: &Path, path: &Path) -> Summary {
    let name = path.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_string();
    match load(dir, &name).and_then(|wf| Ok((discover(&wf)?, wf))) {
        Ok((params, wf)) => Summary {
            description: wf.meta.get("description").and_then(Value::as_str).unwrap_or("").into(),
            params,
            makes_images: makes_images(&wf),
            error: None,
            name,
        },
        Err(e) => Summary { name, description: String::new(), params: vec![], makes_images: false, error: Some(e) },
    }
}

pub fn list(dir: &Path) -> Vec<Summary> {
    let mut paths: Vec<PathBuf> = std::fs::read_dir(dir)
        .map(|rd| rd.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|x| x == "json")).collect())
        .unwrap_or_default();
    paths.sort();
    paths.iter().map(|p| summary(dir, p)).collect()
}

fn coerce(name: &str, kind: &str, value: &Value) -> Result<Value, String> {
    let bad = || format!("parameter '{name}' expects {kind}, got {value}");
    Ok(match kind {
        "string" | "file" => match value {
            Value::String(s) => Value::String(s.clone()),
            other => Value::String(other.to_string()),
        },
        "boolean" => match value {
            Value::Bool(b) => Value::Bool(*b),
            Value::String(s) => match s.trim().to_lowercase().as_str() {
                "true" | "1" | "yes" | "on" => Value::Bool(true),
                "false" | "0" | "no" | "off" => Value::Bool(false),
                _ => return Err(bad()),
            },
            _ => return Err(bad()),
        },
        _ => {
            // Integers exactly when they are written as integers: going through f64 rounds above 2^53, and ComfyUI
            // seeds go up to 2^64 - 1.
            if kind == "integer" {
                let exact = match value {
                    Value::Number(n) => n.as_i64().map(Value::from).or_else(|| n.as_u64().map(Value::from)),
                    Value::String(s) => {
                        let s = s.trim();
                        s.parse::<i64>().ok().map(Value::from).or_else(|| s.parse::<u64>().ok().map(Value::from))
                    }
                    _ => None,
                };
                if let Some(v) = exact {
                    return Ok(v);
                }
            }
            let number = match value {
                Value::Number(n) => n.as_f64().ok_or_else(bad)?,
                Value::String(s) => s.trim().parse::<f64>().map_err(|_| bad())?,
                _ => return Err(bad()),
            };
            if kind == "integer" {
                if number.fract() != 0.0 {
                    return Err(bad());
                }
                Value::from(number as i64)
            } else {
                serde_json::Number::from_f64(number).map(Value::Number).ok_or_else(bad)?
            }
        }
    })
}

pub fn random_seed() -> u64 {
    rand::thread_rng().gen_range(0..(1u64 << 48))
}

/// A copy of the graph with `values` applied (keys are exposed names), plus the seeds used. Exposed seed inputs
/// that were not supplied get a random value.
pub fn apply(wf: &Workflow, values: &Map<String, Value>) -> Result<(Map<String, Value>, Map<String, Value>), String> {
    let params = discover(wf)?;
    let mut graph = wf.graph.clone();
    for (key, value) in values {
        let param = params.iter().find(|p| &p.name == key).ok_or_else(|| {
            let valid: Vec<&str> = params.iter().map(|p| p.name.as_str()).collect();
            format!("unknown parameter '{key}'. Exposed: {}", valid.join(", "))
        })?;
        let v = coerce(key, &param.kind, value)?;
        graph[&param.node_id]["inputs"][&param.input] = v;
    }
    let mut seeds = Map::new();
    for p in params.iter().filter(|p| SEED_INPUTS.contains(&p.input.as_str())) {
        let seed = match values.get(&p.name) {
            Some(_) => graph[&p.node_id]["inputs"][&p.input].clone(),
            None => {
                let s = Value::from(random_seed());
                graph[&p.node_id]["inputs"][&p.input] = s.clone();
                s
            }
        };
        seeds.insert(p.name.clone(), seed);
    }
    Ok((graph, seeds))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn sample() -> Workflow {
        parse(json!({
            "_comfyflow": {"description": "test", "params": {"prompt": "what to draw"}},
            "3": {"class_type": "KSampler", "_meta": {"title": "@sampler"},
                  "inputs": {"seed": 1, "steps": 8, "cfg": 1.0, "sampler_name": "euler", "model": ["4", 0]}},
            "6": {"class_type": "CLIPTextEncode", "_meta": {"title": "@prompt"}, "inputs": {"text": "a fox", "clip": ["4", 1]}},
            "13": {"class_type": "EmptySD3LatentImage", "_meta": {"title": "@size"},
                   "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
            "20": {"class_type": "LoadImage", "_meta": {"title": "@ref"}, "inputs": {"image": "a.png"}},
            "4": {"class_type": "CheckpointLoaderSimple", "_meta": {"title": "Load"}, "inputs": {"ckpt_name": "x"}}
        }))
        .unwrap()
    }

    #[test]
    fn discovers_titled_literals() {
        let params = discover(&sample()).unwrap();
        let names: Vec<&str> = params.iter().map(|p| p.name.as_str()).collect();
        assert_eq!(
            names,
            ["sampler.seed", "sampler.steps", "sampler.cfg", "sampler.sampler_name", "prompt", "size.width", "size.height", "size.batch_size", "ref"]
        );
        let get = |n: &str| params.iter().find(|p| p.name == n).unwrap().clone();
        assert_eq!(get("sampler.steps").kind, "integer");
        assert_eq!(get("sampler.cfg").kind, "number");
        assert_eq!(get("prompt").kind, "string");
        assert_eq!(get("prompt").description, "what to draw");
        assert_eq!(get("ref").kind, "file");
        assert_eq!(get("size.width").class_type, "EmptySD3LatentImage");
        assert!(!makes_images(&sample()));
    }

    #[test]
    fn applies_values_and_randomizes_seed() {
        let wf = sample();
        let values = json!({"prompt": "an owl", "size.width": "832", "sampler.cfg": 2}).as_object().unwrap().clone();
        let (graph, seeds) = apply(&wf, &values).unwrap();
        assert_eq!(graph["6"]["inputs"]["text"], "an owl");
        assert_eq!(graph["13"]["inputs"]["width"], 832);
        assert_eq!(graph["3"]["inputs"]["cfg"], 2.0);
        assert_eq!(graph["3"]["inputs"]["model"], json!(["4", 0]));
        assert_eq!(graph["3"]["inputs"]["seed"], seeds["sampler.seed"]);
        assert!(!graph.contains_key(META_KEY));
    }

    #[test]
    fn keeps_a_supplied_seed() {
        let values = json!({"sampler.seed": 42}).as_object().unwrap().clone();
        let (graph, seeds) = apply(&sample(), &values).unwrap();
        assert_eq!(graph["3"]["inputs"]["seed"], 42);
        assert_eq!(seeds["sampler.seed"], 42);
    }

    #[test]
    fn large_seeds_stay_exact() {
        // 2^53 + 1 and u64::MAX are not representable as f64; both must reach ComfyUI unchanged.
        for seed in ["9007199254740993", "18446744073709551615"] {
            let n: u64 = seed.parse().unwrap();
            for v in [json!(seed), json!(n)] {
                let values = json!({"sampler.seed": v}).as_object().unwrap().clone();
                let (graph, _) = apply(&sample(), &values).unwrap();
                assert_eq!(graph["3"]["inputs"]["seed"].as_u64(), Some(n), "{v}");
            }
        }
        let values = json!({"sampler.steps": "4.0"}).as_object().unwrap().clone();
        assert_eq!(apply(&sample(), &values).unwrap().0["3"]["inputs"]["steps"], 4);
    }

    #[test]
    fn rejects_unknown_and_mistyped() {
        let wf = sample();
        assert!(apply(&wf, json!({"nope": 1}).as_object().unwrap()).unwrap_err().contains("unknown parameter"));
        assert!(apply(&wf, json!({"sampler.steps": 2.5}).as_object().unwrap()).unwrap_err().contains("integer"));
    }

    #[test]
    fn duplicate_names_are_an_error() {
        let wf = parse(json!({
            "1": {"class_type": "A", "_meta": {"title": "@x"}, "inputs": {"v": 1}},
            "2": {"class_type": "B", "_meta": {"title": "@X"}, "inputs": {"v": 2}}
        }))
        .unwrap();
        assert!(discover(&wf).is_err());
    }

    #[test]
    fn ui_format_is_rejected() {
        assert!(parse(json!({"nodes": [], "links": []})).is_none());
        assert!(check_name("../etc").is_err());
    }

    #[test]
    fn slugs_like_comfyflow() {
        assert_eq!(slug("Negative Prompt!"), "negative_prompt");
        assert_eq!(slug("  -a-b- "), "a_b");
    }

    #[test]
    fn repo_workflows_parse() {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../os/creative-workflows/workflows/api");
        if !dir.is_dir() {
            return;
        }
        for s in list(&dir) {
            assert!(s.error.is_none(), "{}: {:?}", s.name, s.error);
            assert_eq!(s.makes_images, !s.name.starts_with("video_"), "{}", s.name);
        }
    }
}
