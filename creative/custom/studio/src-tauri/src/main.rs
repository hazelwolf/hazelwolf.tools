// HazelWolf Studio: a desktop app that generates images through the local ComfyUI and keeps them in project folders.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod catalog;
mod comfy;
mod config;
mod library;
mod workflow;

use comfy::{Comfy, JobState};
use config::Config;
use library::{Generation, Library, Meta, Project};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::{Emitter, Manager, State};

const JOB_DEADLINE: Duration = Duration::from_secs(3600);

struct App {
    cfg: Config,
    comfy: Comfy,
    lib: Arc<Library>,
    specs: Mutex<HashMap<String, Value>>,
    /// Prompt ids the user cancelled. A cancelled queued prompt just vanishes from ComfyUI (no history entry) and an
    /// interrupted one reports an error, so jobs check this set to report "cancelled" rather than "failed".
    cancelled: Arc<Mutex<HashSet<String>>>,
}

#[derive(Serialize)]
struct Info {
    comfy_url: String,
    workflows_dir: String,
    library_dir: String,
    workspace_root: String,
    catalog: String,
}

#[tauri::command]
fn app_info(app: State<'_, App>) -> Info {
    Info {
        comfy_url: app.cfg.comfy_url.clone(),
        workflows_dir: app.cfg.workflows_dir.display().to_string(),
        library_dir: app.lib.root.display().to_string(),
        workspace_root: app.cfg.root.display().to_string(),
        catalog: app.cfg.catalog.display().to_string(),
    }
}

#[tauri::command]
async fn health(app: State<'_, App>) -> Result<Value, String> {
    Ok(match app.comfy.system_stats().await {
        Ok(stats) => {
            let dev = &stats["devices"][0];
            json!({
                "ok": true,
                "version": stats["system"]["comfyui_version"],
                "device": dev["name"],
                "vram_free_mb": dev["vram_free"].as_f64().unwrap_or(0.0) / 1048576.0,
                "vram_total_mb": dev["vram_total"].as_f64().unwrap_or(0.0) / 1048576.0,
            })
        }
        Err(e) => json!({"ok": false, "error": e}),
    })
}

/// The menu: sections, their workflows and the tested models of each, with availability filled in.
#[tauri::command]
fn get_catalog(app: State<'_, App>) -> Result<catalog::Catalog, String> {
    catalog::load(&app.cfg.catalog, &workflow::list(&app.cfg.workflows_dir))
}

/// Workflows with their parameters. When ComfyUI is up each parameter also carries `spec`, the input's
/// definition from `/object_info` (choices for dropdowns, min / max / step for numbers).
#[tauri::command]
async fn list_workflows(app: State<'_, App>) -> Result<Vec<Value>, String> {
    let summaries = workflow::list(&app.cfg.workflows_dir);
    let mut out = Vec::new();
    for s in summaries {
        let mut row = serde_json::to_value(&s).map_err(|e| e.to_string())?;
        for p in row["params"].as_array_mut().into_iter().flatten() {
            let class = p["class_type"].as_str().unwrap_or("").to_string();
            let input = p["input"].as_str().unwrap_or("").to_string();
            let info = cached_spec(&app, &class).await;
            let spec = ["required", "optional"].iter().find_map(|k| info.get(*k).and_then(|m| m.get(&input))).cloned();
            p["spec"] = spec.unwrap_or(Value::Null);
        }
        out.push(row);
    }
    Ok(out)
}

async fn cached_spec(app: &App, class: &str) -> Value {
    if let Some(v) = app.specs.lock().unwrap().get(class) {
        return v.clone();
    }
    match app.comfy.object_info(class).await {
        Ok(v) if !v.is_null() => {
            app.specs.lock().unwrap().insert(class.into(), v.clone());
            v
        }
        _ => Value::Null,
    }
}

#[derive(Deserialize)]
struct GenerateRequest {
    workflow: String,
    params: Map<String, Value>,
    count: u32,
    project: String,
    #[serde(default)]
    task: String,
}

#[derive(Serialize)]
struct Ticket {
    job_id: String,
    prompt_id: Option<String>,
    params: Map<String, Value>,
    error: Option<String>,
}

#[derive(Serialize, Clone)]
struct JobEvent {
    job_id: String,
    state: String,
    position: usize,
    seconds: f64,
    error: Option<String>,
    generations: Vec<Generation>,
}

/// Submit the workflow `count` times. A supplied seed becomes seed, seed+1, ...; a missing one is random per run.
#[tauri::command]
async fn generate(handle: tauri::AppHandle, app: State<'_, App>, req: GenerateRequest) -> Result<Vec<Ticket>, String> {
    let wf = workflow::load(&app.cfg.workflows_dir, &req.workflow)?;
    let params = workflow::discover(&wf)?;
    library::check_project_name(&req.project)?;
    let seed_names: Vec<String> =
        params.iter().filter(|p| p.input == "seed" || p.input == "noise_seed").map(|p| p.name.clone()).collect();
    let mut tickets = Vec::new();
    for i in 0..req.count.clamp(1, 8) {
        let mut values = req.params.clone();
        for name in &seed_names {
            if let Some(seed) = values.get(name).and_then(|v| v.as_u64().or_else(|| v.as_str()?.trim().parse().ok())) {
                values.insert(name.clone(), json!(seed.wrapping_add(i as u64)));
            }
        }
        let job_id = library::new_id();
        let applied = workflow::apply(&wf, &values);
        let (graph, seeds) = match applied {
            Ok(x) => x,
            Err(e) => {
                tickets.push(Ticket { job_id, prompt_id: None, params: values, error: Some(e) });
                continue;
            }
        };
        for (k, v) in seeds {
            values.insert(k, v);
        }
        match app.comfy.submit(&graph, "studio").await {
            Ok(prompt_id) => {
                spawn_job(handle.clone(), &app, job_id.clone(), prompt_id.clone(), req.workflow.clone(), req.task.clone(), values.clone(), req.project.clone());
                tickets.push(Ticket { job_id, prompt_id: Some(prompt_id), params: values, error: None });
            }
            Err(e) => tickets.push(Ticket { job_id, prompt_id: None, params: values, error: Some(e) }),
        }
    }
    Ok(tickets)
}

fn spawn_job(
    handle: tauri::AppHandle,
    app: &App,
    job_id: String,
    prompt_id: String,
    workflow: String,
    task: String,
    params: Map<String, Value>,
    project: String,
) {
    let comfy = app.comfy.clone();
    let lib = app.lib.clone();
    let cancelled = app.cancelled.clone();
    tauri::async_runtime::spawn(async move {
        let was_cancelled = || cancelled.lock().map(|mut s| s.remove(&prompt_id)).unwrap_or(false);
        let started = Instant::now();
        let emit = |state: &str, position: usize, error: Option<String>, generations: Vec<Generation>| {
            let ev = JobEvent {
                job_id: job_id.clone(),
                state: state.into(),
                position,
                seconds: started.elapsed().as_secs_f64(),
                error,
                generations,
            };
            let _ = handle.emit("job", ev);
        };
        let mut failures = 0;
        loop {
            if started.elapsed() > JOB_DEADLINE {
                emit("failed", 0, Some("timed out after an hour; it may still finish in ComfyUI".into()), vec![]);
                return;
            }
            match comfy.state(&prompt_id).await {
                Ok(JobState::Queued(pos)) => emit("queued", pos, None, vec![]),
                Ok(JobState::Running) => emit("running", 0, None, vec![]),
                Ok(JobState::Failed(_) | JobState::Missing) if was_cancelled() => return emit("cancelled", 0, None, vec![]),
                Ok(JobState::Failed(e)) => return emit("failed", 0, Some(e), vec![]),
                Ok(JobState::Missing) => return emit("failed", 0, Some("ComfyUI dropped the job".into()), vec![]),
                Ok(JobState::Done(images)) => {
                    was_cancelled(); // cancelled too late to stop it: keep the image, forget the request
                    let seconds = started.elapsed().as_secs_f64();
                    let mut saved = Vec::new();
                    for image in &images {
                        let bytes = match comfy.view(image).await {
                            Ok(b) => b,
                            Err(e) => return emit("failed", 0, Some(e), saved),
                        };
                        let ext = image.filename.rsplit('.').next().unwrap_or("png").to_lowercase();
                        let meta = Meta {
                            prompt: params.get("prompt").and_then(Value::as_str).unwrap_or("").into(),
                            workflow: workflow.clone(),
                            task: task.clone(),
                            params: params.clone(),
                            created: chrono::Local::now().to_rfc3339(),
                            seconds: (seconds * 10.0).round() / 10.0,
                            prompt_id: prompt_id.clone(),
                            ..Default::default()
                        };
                        match lib.save(&project, meta, &bytes, &ext) {
                            Ok(g) => saved.push(g),
                            Err(e) => return emit("failed", 0, Some(e), saved),
                        }
                    }
                    if saved.is_empty() {
                        return emit("failed", 0, Some("the workflow finished without an image output".into()), saved);
                    }
                    return emit("done", 0, None, saved);
                }
                Err(e) => {
                    failures += 1;
                    if failures > 20 {
                        return emit("failed", 0, Some(e), vec![]);
                    }
                }
            }
            tokio::time::sleep(Duration::from_millis(500)).await;
        }
    });
}

#[tauri::command]
async fn cancel_job(app: State<'_, App>, prompt_id: String) -> Result<(), String> {
    // Mark it first: a queued prompt vanishes as soon as it is deleted, and the job may poll before we return.
    app.cancelled.lock().map_err(|e| e.to_string())?.insert(prompt_id.clone());
    let res = app.comfy.cancel(&prompt_id).await;
    if res.is_err() {
        app.cancelled.lock().map_err(|e| e.to_string())?.remove(&prompt_id);
    }
    res
}

/// Front-end errors and notes, printed to the terminal that started the app.
#[tauri::command]
fn ui_log(level: String, message: String) {
    eprintln!("[ui {level}] {message}");
}

#[tauri::command]
fn list_projects(app: State<'_, App>) -> Result<Vec<Project>, String> {
    app.lib.projects()
}

#[tauri::command]
fn create_project(app: State<'_, App>, name: String) -> Result<Project, String> {
    app.lib.create_project(&name)
}

#[tauri::command]
fn rename_project(app: State<'_, App>, from: String, to: String) -> Result<(), String> {
    app.lib.rename_project(&from, &to)
}

#[tauri::command]
fn delete_project(app: State<'_, App>, name: String) -> Result<(), String> {
    app.lib.delete_project(&name)
}

#[tauri::command]
fn list_generations(app: State<'_, App>, project: Option<String>) -> Result<Vec<Generation>, String> {
    app.lib.generations(project.as_deref())
}

#[tauri::command]
fn move_generations(app: State<'_, App>, ids: Vec<String>, project: String) -> Result<usize, String> {
    app.lib.move_to(&ids, &project)
}

#[tauri::command]
fn trash_generations(app: State<'_, App>, ids: Vec<String>) -> Result<usize, String> {
    app.lib.trash(&ids)
}

#[tauri::command]
fn restore_generations(app: State<'_, App>, ids: Vec<String>, project: String) -> Result<usize, String> {
    app.lib.restore(&ids, &project)
}

#[tauri::command]
fn set_favorite(app: State<'_, App>, id: String, favorite: bool) -> Result<Generation, String> {
    app.lib.set_favorite(&id, favorite)
}

/// Open a project folder (or the library) in the system file manager.
#[tauri::command]
fn open_folder(app: State<'_, App>, project: Option<String>) -> Result<(), String> {
    let dir = match project {
        Some(p) => app.lib.root.join(library::check_project_name(&p)?),
        None => app.lib.root.clone(),
    };
    let opener = if cfg!(target_os = "macos") { "open" } else { "xdg-open" };
    std::process::Command::new(opener).arg(&dir).spawn().map(|_| ()).map_err(|e| format!("{opener}: {e}"))
}

fn serve_file(lib: &Library, uri_path: &str) -> tauri::http::Response<Vec<u8>> {
    let rel = percent_encoding::percent_decode_str(uri_path.trim_start_matches('/')).decode_utf8_lossy().to_string();
    let Some(path) = lib.resolve(&rel) else {
        return tauri::http::Response::builder().status(404).body(Vec::new()).unwrap();
    };
    let mime = match path.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase().as_str() {
        "jpg" | "jpeg" => "image/jpeg",
        "webp" => "image/webp",
        _ => "image/png",
    };
    match std::fs::read(&path) {
        Ok(bytes) => tauri::http::Response::builder()
            .header("Content-Type", mime)
            .header("Cache-Control", "max-age=31536000, immutable")
            .body(bytes)
            .unwrap(),
        Err(_) => tauri::http::Response::builder().status(404).body(Vec::new()).unwrap(),
    }
}

fn main() {
    let cfg = Config::load();
    let lib = Arc::new(Library::new(cfg.library_dir.clone()));
    let scheme_lib = lib.clone();
    let state = App {
        comfy: Comfy::new(&cfg.comfy_url),
        cfg,
        lib,
        specs: Mutex::new(HashMap::new()),
        cancelled: Arc::new(Mutex::new(HashSet::new())),
    };
    tauri::Builder::default()
        .register_uri_scheme_protocol("studio", move |_ctx, request| serve_file(&scheme_lib, request.uri().path()))
        .setup(|app| {
            let _ = app.state::<App>().lib.projects();
            // Window icon for platforms that read it from the window. GNOME's dock and app grid use the desktop
            // entry instead (install-desktop-entry.sh).
            if let Some(window) = app.get_webview_window("main") {
                window.set_icon(tauri::image::Image::from_bytes(include_bytes!("../icons/icon.png"))?)?;
            }
            Ok(())
        })
        .manage(state)
        .invoke_handler(tauri::generate_handler![
            app_info,
            health,
            list_workflows,
            get_catalog,
            generate,
            cancel_job,
            list_projects,
            create_project,
            rename_project,
            delete_project,
            list_generations,
            move_generations,
            trash_generations,
            restore_generations,
            set_favorite,
            open_folder,
            ui_log
        ])
        .run(tauri::generate_context!())
        .expect("error while running HazelWolf Studio");
}
