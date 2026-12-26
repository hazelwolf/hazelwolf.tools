//! A small client for ComfyUI's HTTP API.

use serde_json::{json, Map, Value};
use std::time::Duration;

#[derive(Clone)]
pub struct Comfy {
    pub url: String,
    http: reqwest::Client,
}

/// One output image of a finished prompt.
#[derive(Debug, Clone)]
pub struct OutputImage {
    pub filename: String,
    pub subfolder: String,
    pub kind: String,
}

#[derive(Debug, Clone)]
pub enum JobState {
    Queued(usize),
    Running,
    Done(Vec<OutputImage>),
    Failed(String),
    Missing,
}

impl Comfy {
    pub fn new(url: &str) -> Comfy {
        let http = reqwest::Client::builder().timeout(Duration::from_secs(60)).build().expect("http client");
        Comfy { url: url.trim_end_matches('/').into(), http }
    }

    fn unreachable(&self) -> String {
        format!("ComfyUI is not reachable at {}. Start it with creative/os/creative-workflows/run.sh", self.url)
    }

    async fn get(&self, path: &str) -> Result<Value, String> {
        let resp = self.http.get(format!("{}{path}", self.url)).send().await.map_err(|_| self.unreachable())?;
        resp.json().await.map_err(|e| format!("bad reply from ComfyUI for {path}: {e}"))
    }

    pub async fn system_stats(&self) -> Result<Value, String> {
        let s = tokio::time::timeout(Duration::from_secs(3), self.get("/system_stats")).await;
        s.unwrap_or_else(|_| Err(self.unreachable()))
    }

    /// Input specs of one node class: `{required: {...}, optional: {...}}`.
    pub async fn object_info(&self, class: &str) -> Result<Value, String> {
        let path = format!("/object_info/{}", percent_encoding::utf8_percent_encode(class, percent_encoding::NON_ALPHANUMERIC));
        let info = self.get(&path).await?;
        Ok(info.get(class).and_then(|c| c.get("input")).cloned().unwrap_or(Value::Null))
    }

    pub async fn submit(&self, graph: &Map<String, Value>, client_id: &str) -> Result<String, String> {
        let body = json!({"prompt": graph, "client_id": client_id});
        let resp = self.http.post(format!("{}/prompt", self.url)).json(&body).send().await.map_err(|_| self.unreachable())?;
        let ok = resp.status().is_success();
        let value: Value = resp.json().await.unwrap_or(Value::Null);
        if !ok {
            return Err(format!("ComfyUI rejected the workflow: {}", reject_message(&value)));
        }
        value["prompt_id"].as_str().map(String::from).ok_or_else(|| "ComfyUI gave no prompt_id".into())
    }

    pub async fn state(&self, prompt_id: &str) -> Result<JobState, String> {
        let history = self.get(&format!("/history/{prompt_id}")).await?;
        if let Some(entry) = history.get(prompt_id) {
            return Ok(summarize(entry));
        }
        let queue = self.get("/queue").await?;
        let has = |key: &str| -> Option<usize> {
            queue[key].as_array()?.iter().position(|item| item.get(1).and_then(Value::as_str) == Some(prompt_id))
        };
        if has("queue_running").is_some() {
            return Ok(JobState::Running);
        }
        if let Some(pos) = has("queue_pending") {
            return Ok(JobState::Queued(pos + 1));
        }
        // It may have finished between the two requests above: it left the queue after the first history read.
        let history = self.get(&format!("/history/{prompt_id}")).await?;
        Ok(history.get(prompt_id).map(summarize).unwrap_or(JobState::Missing))
    }

    pub async fn view(&self, image: &OutputImage) -> Result<Vec<u8>, String> {
        let resp = self
            .http
            .get(format!("{}/view", self.url))
            .query(&[("filename", &image.filename), ("subfolder", &image.subfolder), ("type", &image.kind)])
            .send()
            .await
            .map_err(|_| self.unreachable())?;
        if !resp.status().is_success() {
            return Err(format!("ComfyUI could not serve {}: {}", image.filename, resp.status()));
        }
        resp.bytes().await.map(|b| b.to_vec()).map_err(|e| e.to_string())
    }

    /// Stop a prompt: interrupt it when running, otherwise remove it from the queue.
    pub async fn cancel(&self, prompt_id: &str) -> Result<(), String> {
        let running = matches!(self.state(prompt_id).await?, JobState::Running);
        let req = if running {
            self.http.post(format!("{}/interrupt", self.url)).json(&json!({"prompt_id": prompt_id}))
        } else {
            self.http.post(format!("{}/queue", self.url)).json(&json!({"delete": [prompt_id]}))
        };
        req.send().await.map_err(|_| self.unreachable())?;
        Ok(())
    }
}

pub fn reject_message(body: &Value) -> String {
    let mut parts = Vec::new();
    if let Some(err) = body.get("error") {
        let t = err["type"].as_str().unwrap_or("error");
        let m = err["message"].as_str().unwrap_or("");
        parts.push(format!("{t}: {m}").trim().to_string());
    }
    if let Some(nodes) = body.get("node_errors").and_then(Value::as_object) {
        for (id, info) in nodes {
            for item in info["errors"].as_array().into_iter().flatten() {
                parts.push(format!(
                    "node {id} ({}): {} {}",
                    info["class_type"].as_str().unwrap_or(""),
                    item["message"].as_str().unwrap_or(""),
                    item["details"].as_str().unwrap_or("")
                ));
            }
        }
    }
    if parts.is_empty() {
        body.to_string().chars().take(300).collect()
    } else {
        parts.join("; ")
    }
}

/// Turn a `/history/<id>` entry into a final state.
pub fn summarize(entry: &Value) -> JobState {
    let status = &entry["status"];
    for msg in status["messages"].as_array().into_iter().flatten() {
        let event = msg.get(0).and_then(Value::as_str).unwrap_or("");
        let data = msg.get(1).cloned().unwrap_or(Value::Null);
        if event == "execution_error" {
            return JobState::Failed(format!(
                "{} (node {}): {}",
                data["node_type"].as_str().unwrap_or("?"),
                data["node_id"].as_str().unwrap_or("?"),
                data["exception_message"].as_str().unwrap_or("").trim()
            ));
        }
        if event == "execution_interrupted" {
            return JobState::Failed("cancelled".into());
        }
    }
    if status["status_str"].as_str() == Some("error") {
        return JobState::Failed("ComfyUI reported an error".into());
    }
    let mut images = Vec::new();
    for output in entry["outputs"].as_object().into_iter().flat_map(|o| o.values()) {
        for item in output["images"].as_array().into_iter().flatten() {
            if let Some(filename) = item["filename"].as_str() {
                images.push(OutputImage {
                    filename: filename.into(),
                    subfolder: item["subfolder"].as_str().unwrap_or("").into(),
                    kind: item["type"].as_str().unwrap_or("output").into(),
                });
            }
        }
    }
    // Prefer saved outputs over previews when a graph has both.
    if images.iter().any(|i| i.kind == "output") {
        images.retain(|i| i.kind == "output");
    }
    JobState::Done(images)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summarize_success_prefers_outputs() {
        let entry = json!({
            "status": {"status_str": "success", "messages": [["execution_start", {}]]},
            "outputs": {
                "9": {"images": [{"filename": "a.png", "subfolder": "", "type": "output"}]},
                "10": {"images": [{"filename": "p.png", "subfolder": "", "type": "temp"}]}
            }
        });
        match summarize(&entry) {
            JobState::Done(imgs) => {
                assert_eq!(imgs.len(), 1);
                assert_eq!(imgs[0].filename, "a.png");
            }
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn summarize_error() {
        let entry = json!({"status": {"status_str": "error", "messages": [
            ["execution_error", {"node_type": "KSampler", "node_id": "3", "exception_message": "CUDA out of memory\n"}]
        ]}, "outputs": {}});
        match summarize(&entry) {
            JobState::Failed(msg) => assert_eq!(msg, "KSampler (node 3): CUDA out of memory"),
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn reject_message_lists_node_errors() {
        let body = json!({"error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation"},
            "node_errors": {"3": {"class_type": "KSampler", "errors": [{"message": "Value not in list", "details": "sampler_name: 'x'"}]}}});
        let msg = reject_message(&body);
        assert!(msg.contains("prompt_outputs_failed_validation"));
        assert!(msg.contains("node 3 (KSampler): Value not in list sampler_name: 'x'"));
    }
}
