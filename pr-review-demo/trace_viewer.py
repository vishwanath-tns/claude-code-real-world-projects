"""Local GUI Trace Inspector for Project 3 (Automated PR Code Review).

Zero-dependency Python stdlib HTTP server that reads `traces/<YYYY-MM-DD_HH-MM-SS>/`
and renders an interactive 3-pane inspector for every Claude CLI call:
  - Top bar: Run selector by Date & Time + summary metrics
  - Left sidebar: Parallel specialist calls (security, bugs, style)
  - Center pane: Call input (command, prompt, schema) + Turn-by-Turn tool timeline
  - Right pane: Raw JSON / NDJSON inspector with search & copy

Usage:
    python trace_viewer.py
    python trace_viewer.py --port 8770
"""

from __future__ import annotations

import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
TRACES_DIR = BASE_DIR / "traces"
SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
REVIEWER_ORDER = ("security", "bugs", "style")


def _is_safe_segment(value: str) -> bool:
    return bool(value and SAFE_SEGMENT_RE.match(value) and ".." not in value)


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _parse_ndjson_lines(raw_text: str) -> list[Any]:
    events: list[Any] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            events.append(json.loads(stripped))
        except json.JSONDecodeError:
            events.append({"type": "unparsed", "raw": line})
    return events


def list_runs() -> list[dict[str, Any]]:
    """Return all recorded runs in traces/, newest first."""
    if not TRACES_DIR.is_dir():
        return []
    runs: list[dict[str, Any]] = []
    for entry in sorted(TRACES_DIR.iterdir(), key=lambda p: p.name, reverse=True):
        if not entry.is_dir():
            continue
        manifest = _read_json(entry / "run-manifest.json")
        if isinstance(manifest, dict):
            runs.append(manifest)
        else:
            # Fallback for partial/failed runs without a manifest yet
            calls = []
            for sub in sorted(entry.iterdir()):
                if sub.is_dir():
                    meta = _read_json(sub / "call-meta.json")
                    if isinstance(meta, dict):
                        calls.append(meta)
            if calls:
                runs.append(
                    {
                        "run_id": entry.name,
                        "started_display": entry.name.replace("_", " "),
                        "final_gate": "INCOMPLETE",
                        "gate_reason": "Run did not finish writing run-manifest.json.",
                        "total_cost_usd": round(sum(float(c.get("cost_usd", 0.0)) for c in calls), 6),
                        "total_tool_calls": sum(int(c.get("total_tool_calls", 0)) for c in calls),
                        "total_findings": sum(int(c.get("findings_count", 0)) for c in calls),
                        "timing": {"parallel_wall_clock_s": 0.0, "sequential_sum_s": 0.0, "speedup_x": 1.0},
                        "calls": calls,
                    }
                )
    return runs


def get_run_detail(run_id: str) -> dict[str, Any] | None:
    if not _is_safe_segment(run_id):
        return None
    run_dir = TRACES_DIR / run_id
    if not run_dir.is_dir():
        return None
    manifest = _read_json(run_dir / "run-manifest.json") or {"run_id": run_id}
    call_metas: list[dict[str, Any]] = []
    seen = set()
    for name in REVIEWER_ORDER:
        sub = run_dir / name
        if sub.is_dir():
            meta = _read_json(sub / "call-meta.json")
            if isinstance(meta, dict):
                call_metas.append(meta)
                seen.add(name)
    for sub in sorted(run_dir.iterdir()):
        if sub.is_dir() and sub.name not in seen:
            meta = _read_json(sub / "call-meta.json")
            if isinstance(meta, dict):
                call_metas.append(meta)
    return {"manifest": manifest, "calls": call_metas}


def _group_turns_by_message_id(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group assistant stream events sharing the same message_id into logical API turns."""
    grouped: list[dict[str, Any]] = []
    by_msg: dict[str, dict[str, Any]] = {}
    for t in turns:
        msg_id = t.get("message_id") or f"event-{t.get('event_index')}"
        indices = list(t.get("event_indices") or ([t["event_index"]] if t.get("event_index") is not None else []))
        tool_calls = []
        for tc in t.get("tool_calls") or []:
            tc_copy = dict(tc)
            if "event_index" not in tc_copy and t.get("event_index") is not None:
                tc_copy["event_index"] = t["event_index"]
            tool_calls.append(tc_copy)

        if msg_id in by_msg:
            cur = by_msg[msg_id]
            for idx in indices:
                if idx not in cur["event_indices"]:
                    cur["event_indices"].append(idx)
            if t.get("stop_reason"):
                cur["stop_reason"] = t["stop_reason"]
            if t.get("usage"):
                cur["usage"] = t["usage"]
            cur["texts"].extend(t.get("texts") or [])
            cur["thinkings"].extend(t.get("thinkings") or [])
            cur["tool_calls"].extend(tool_calls)
        else:
            item = {
                "turn_number": len(grouped) + 1,
                "event_index": indices[0] if indices else None,
                "event_indices": indices,
                "message_id": t.get("message_id"),
                "model": t.get("model"),
                "stop_reason": t.get("stop_reason"),
                "usage": t.get("usage") or {},
                "texts": list(t.get("texts") or []),
                "thinkings": list(t.get("thinkings") or []),
                "tool_calls": tool_calls,
            }
            grouped.append(item)
            by_msg[msg_id] = item
    return grouped


def get_call_detail(run_id: str, reviewer: str) -> dict[str, Any] | None:
    if not (_is_safe_segment(run_id) and _is_safe_segment(reviewer)):
        return None
    call_dir = TRACES_DIR / run_id / reviewer
    if not call_dir.is_dir():
        return None
    raw_ndjson = _read_text(call_dir / "raw-stdout.ndjson")
    parsed = _read_json(call_dir / "parsed-turns.json") or {}
    if isinstance(parsed.get("turns"), list):
        parsed["turns"] = _group_turns_by_message_id(parsed["turns"])
    return {
        "run_id": run_id,
        "reviewer": reviewer,
        "meta": _read_json(call_dir / "call-meta.json") or {},
        "prompt": _read_text(call_dir / "input-prompt.md"),
        "schema": _read_json(call_dir / "input-schema.json") or {},
        "parsed": parsed,
        "raw_events": _parse_ndjson_lines(raw_ndjson),
        "raw_ndjson": raw_ndjson,
        "stderr": _read_text(call_dir / "raw-stderr.txt"),
    }


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Project 3 — Claude CLI Trace Inspector</title>
<style>
  :root {
    --bg: #0d1117;
    --panel: #161b22;
    --panel-2: #1c222b;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #58a6ff;
    --green: #3fb950;
    --yellow: #d29922;
    --red: #f85149;
    --purple: #bc8cff;
    --orange: #ffa657;
    --code-bg: #0b0f14;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; height: 100%; background: var(--bg); color: var(--text);
    font-family: var(--font-sans); font-size: 13px; overflow: hidden;
  }
  .app { display: flex; flex-direction: column; height: 100vh; }

  /* Top Bar */
  .topbar {
    display: flex; align-items: center; gap: 12px; padding: 10px 16px;
    background: var(--panel); border-bottom: 1px solid var(--border); flex-wrap: wrap;
  }
  .brand { font-weight: 700; font-size: 14px; color: var(--text); display: flex; align-items: center; gap: 8px; }
  .brand-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--accent); display: inline-block; }
  select, button, input {
    background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 5px 10px; font-size: 12px; font-family: inherit;
  }
  select { min-width: 280px; cursor: pointer; }
  button { cursor: pointer; transition: border-color 0.15s, background 0.15s; }
  button:hover { border-color: var(--accent); background: #222a36; }
  button.active { background: #1f334d; border-color: var(--accent); color: #fff; }
  .badges { display: flex; align-items: center; gap: 8px; margin-left: auto; flex-wrap: wrap; }
  .badge {
    padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    border: 1px solid var(--border); background: var(--panel-2); color: var(--text);
  }
  .badge.red { border-color: rgba(248,81,73,0.5); background: rgba(248,81,73,0.14); color: #ff7b72; }
  .badge.yellow { border-color: rgba(210,153,34,0.5); background: rgba(210,153,34,0.14); color: #e3b341; }
  .badge.green { border-color: rgba(63,185,80,0.5); background: rgba(63,185,80,0.14); color: #56d364; }
  .badge.blue { border-color: rgba(88,166,255,0.5); background: rgba(88,166,255,0.14); color: #79c0ff; }
  .badge.purple { border-color: rgba(188,140,255,0.5); background: rgba(188,140,255,0.14); color: #d2a8ff; }

  /* Main 3-Pane Workspace */
  .main { display: grid; grid-template-columns: 270px 1fr 440px; flex: 1; min-height: 0; }
  .pane { display: flex; flex-direction: column; min-height: 0; border-right: 1px solid var(--border); }
  .pane:last-child { border-right: none; }
  .pane-header {
    padding: 9px 12px; background: var(--panel); border-bottom: 1px solid var(--border);
    font-weight: 600; font-size: 12px; color: var(--muted); text-transform: uppercase;
    letter-spacing: 0.04em; display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .pane-body { flex: 1; overflow-y: auto; padding: 12px; }

  /* Left Sidebar: Specialist Cards */
  .call-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    padding: 10px 12px; margin-bottom: 10px; cursor: pointer; transition: border-color 0.15s, background 0.15s;
  }
  .call-card:hover { border-color: #4c5766; background: var(--panel-2); }
  .call-card.selected { border-color: var(--accent); background: #162233; }
  .call-card-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
  .call-name { font-weight: 700; font-size: 14px; text-transform: capitalize; }
  .call-meta-row { font-size: 11px; color: var(--muted); display: flex; justify-content: space-between; margin: 3px 0; }
  .tool-pills { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
  .tool-pill {
    font-family: var(--font-mono); font-size: 10px; padding: 2px 6px; border-radius: 4px;
    background: #1f2937; border: 1px solid #374151; color: #93c5fd;
  }

  /* Center Pane */
  .filter-bar { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    margin-bottom: 12px; overflow: hidden;
  }
  .card.selected-event { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(88,166,255,0.35); }
  .card-head {
    padding: 9px 12px; background: var(--panel-2); border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; gap: 8px; cursor: pointer;
  }
  .card-title { font-weight: 600; font-size: 13px; display: flex; align-items: center; gap: 8px; }
  .card-sub { font-size: 11px; color: var(--muted); font-family: var(--font-mono); }
  .card-body { padding: 10px 12px; }
  .kv-grid { display: grid; grid-template-columns: 140px 1fr; gap: 5px 10px; font-size: 12px; }
  .kv-k { color: var(--muted); }
  .kv-v { font-family: var(--font-mono); word-break: break-word; }

  .code-box {
    background: var(--code-bg); border: 1px solid var(--border); border-radius: 6px;
    padding: 8px 10px; font-family: var(--font-mono); font-size: 11.5px; line-height: 1.45;
    white-space: pre-wrap; word-break: break-word; max-height: 260px; overflow-y: auto;
  }
  .tool-block {
    border: 1px solid #2d3b4e; background: #111824; border-radius: 7px;
    padding: 8px 10px; margin-top: 8px;
  }
  .tool-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
  .tool-name { font-family: var(--font-mono); font-weight: 700; color: var(--orange); font-size: 12px; }
  .tool-target { font-family: var(--font-mono); color: var(--accent); font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 420px; }
  .tool-result-box {
    margin-top: 8px; border-top: 1px dashed var(--border); padding-top: 7px;
  }
  .tool-result-head {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    font-size: 11px; color: var(--muted); margin-bottom: 4px;
  }
  .assistant-text {
    background: #141c24; border-left: 3px solid var(--accent); padding: 7px 10px;
    border-radius: 4px; margin-bottom: 8px; white-space: pre-wrap; line-height: 1.45;
  }
  .thinking-text {
    background: #1a1624; border-left: 3px solid var(--purple); padding: 7px 10px;
    border-radius: 4px; margin-bottom: 8px; white-space: pre-wrap; color: #c9b6e4; font-size: 12px;
  }
  table.findings { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }
  table.findings th, table.findings td {
    border: 1px solid var(--border); padding: 6px 8px; text-align: left; vertical-align: top;
  }
  table.findings th { background: var(--panel-2); color: var(--muted); font-size: 11px; }

  /* Right Pane: Raw JSON Inspector */
  .json-toolbar {
    display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 12px;
    background: var(--panel); border-bottom: 1px solid var(--border);
  }
  .json-search { flex: 1; min-width: 140px; }
  .json-view {
    flex: 1; overflow: auto; margin: 0; padding: 12px; background: var(--code-bg);
    font-family: var(--font-mono); font-size: 11.5px; line-height: 1.48;
    white-space: pre-wrap; word-break: break-word; color: #c9d1d9;
  }
  mark.hl { background: #9e6a03; color: #fff; padding: 0 2px; border-radius: 2px; }
  .empty { color: var(--muted); padding: 24px; text-align: center; }
  details summary { cursor: pointer; color: var(--accent); font-size: 12px; user-select: none; }
</style>
</head>
<body>
<div class="app">
  <div class="topbar">
    <div class="brand"><span class="brand-dot"></span>Claude CLI Trace Inspector <span style="color:var(--muted);font-weight:400;">(Project 3)</span></div>
    <select id="runSelect" title="Select a recorded run by Date & Time"></select>
    <button id="refreshBtn" title="Reload traces from disk">Refresh</button>
    <div class="badges" id="runBadges"></div>
  </div>

  <div class="main">
    <!-- Left Pane: 3 Specialist Calls -->
    <div class="pane">
      <div class="pane-header">
        <span>Claude CLI Calls</span>
        <span id="callCountLabel">0</span>
      </div>
      <div class="pane-body" id="callsList">
        <div class="empty">No runs loaded yet.</div>
      </div>
    </div>

    <!-- Center Pane: Turn-by-Turn Flow -->
    <div class="pane">
      <div class="pane-header">
        <span id="centerTitle">Turn-by-Turn Trace</span>
        <span id="centerTiming" class="card-sub"></span>
      </div>
      <div class="pane-body" id="timelinePane">
        <div class="empty">Select a specialist call on the left to inspect every turn and tool call.</div>
      </div>
    </div>

    <!-- Right Pane: Raw JSON Inspector -->
    <div class="pane">
      <div class="pane-header">
        <span id="rightTitle">Raw JSON Inspector</span>
        <button id="copyJsonBtn" style="padding:2px 8px;font-size:11px;">Copy</button>
      </div>
      <div class="json-toolbar">
        <button class="json-tab active" data-mode="selected">Selected</button>
        <button class="json-tab" data-mode="ndjson">Full NDJSON</button>
        <button class="json-tab" data-mode="meta">Call Meta</button>
        <button class="json-tab" data-mode="prompt">Prompt</button>
        <button class="json-tab" data-mode="schema">Schema</button>
        <button class="json-tab" data-mode="stderr">Stderr</button>
        <input id="jsonSearch" class="json-search" type="text" placeholder="Search JSON..." />
      </div>
      <pre class="json-view" id="jsonView">Select any card to view its exact raw JSON.</pre>
    </div>
  </div>
</div>

<script>
const state = {
  runs: [],
  runId: null,
  runDetail: null,
  reviewer: null,
  callDetail: null,
  filter: "all",
  rightMode: "selected",
  selectedLabel: "Final Result",
  selectedData: null,
  selectedEventIdx: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function gateBadgeClass(gate) {
  if (gate === "BLOCK_PR" || gate === "CRITICAL" || gate === "HIGH") return "red";
  if (gate === "NEEDS_CHANGES" || gate === "MEDIUM") return "yellow";
  if (gate === "APPROVE" || gate === "LOW") return "green";
  return "blue";
}

function shortTime(iso) {
  if (!iso) return "--:--:--";
  const m = String(iso).match(/T(\d{2}:\d{2}:\d{2})/);
  return m ? m[1] : iso;
}

function summarizeToolInput(name, input) {
  if (!input || typeof input !== "object") return "";
  if (input.file_path) return input.file_path;
  if (input.pattern && input.path) return `${input.pattern} in ${input.path}`;
  if (input.pattern) return input.pattern;
  if (name === "StructuredOutput") return `verdict=${input.verdict || "?"}, findings=${(input.findings || []).length}`;
  const keys = Object.keys(input);
  return keys.length ? JSON.stringify(input).slice(0, 90) : "";
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return await res.json();
}

async function loadRuns(keepSelection = false) {
  const data = await fetchJson("/api/runs");
  state.runs = data.runs || [];
  const sel = document.getElementById("runSelect");
  sel.innerHTML = "";
  if (!state.runs.length) {
    sel.innerHTML = '<option value="">No traces found — run python review_pr.py</option>';
    document.getElementById("callsList").innerHTML = '<div class="empty">No traces recorded yet.<br/>Run <code>python review_pr.py</code> to generate your first trace.</div>';
    document.getElementById("timelinePane").innerHTML = '<div class="empty">Waiting for traces...</div>';
    document.getElementById("runBadges").innerHTML = "";
    return;
  }
  for (const r of state.runs) {
    const opt = document.createElement("option");
    opt.value = r.run_id;
    const wall = r.timing ? `${Number(r.timing.parallel_wall_clock_s || 0).toFixed(2)}s` : "";
    const cost = `$${Number(r.total_cost_usd || 0).toFixed(4)}`;
    opt.textContent = `${r.started_display || r.run_id} — ${r.final_gate || "?"} — ${cost} — ${wall}`;
    sel.appendChild(opt);
  }
  const targetId = (keepSelection && state.runId && state.runs.some(r => r.run_id === state.runId))
    ? state.runId
    : state.runs[0].run_id;
  sel.value = targetId;
  await selectRun(targetId);
}

async function selectRun(runId) {
  state.runId = runId;
  state.runDetail = await fetchJson(`/api/runs/${encodeURIComponent(runId)}`);
  renderTopBadges();
  renderCallsList();
  const calls = state.runDetail.calls || [];
  if (calls.length) {
    const nextReviewer = calls.some(c => c.reviewer === state.reviewer) ? state.reviewer : calls[0].reviewer;
    await selectCall(nextReviewer);
  }
}

function renderTopBadges() {
  const m = state.runDetail?.manifest || {};
  const t = m.timing || {};
  const badges = [
    `<span class="badge ${gateBadgeClass(m.final_gate)}">Gate: ${esc(m.final_gate || "?")}</span>`,
    `<span class="badge blue">Wall: ${Number(t.parallel_wall_clock_s || 0).toFixed(2)}s (${Number(t.speedup_x || 1).toFixed(2)}x)</span>`,
    `<span class="badge purple">Cost: $${Number(m.total_cost_usd || 0).toFixed(4)}</span>`,
    `<span class="badge">Tools: ${esc(m.total_tool_calls ?? 0)}</span>`,
    `<span class="badge">Findings: ${esc(m.total_findings ?? 0)}</span>`,
  ];
  document.getElementById("runBadges").innerHTML = badges.join("");
}

function renderCallsList() {
  const calls = state.runDetail?.calls || [];
  document.getElementById("callCountLabel").textContent = String(calls.length);
  const el = document.getElementById("callsList");
  if (!calls.length) {
    el.innerHTML = '<div class="empty">No specialist calls in this run.</div>';
    return;
  }
  el.innerHTML = calls.map(c => {
    const active = c.reviewer === state.reviewer ? "selected" : "";
    const toolEntries = Object.entries(c.tool_counts || {});
    const pills = toolEntries.map(([k, v]) => `<span class="tool-pill">${esc(k)} ×${v}</span>`).join("");
    const rcBadge = c.exit_code === 0 ? "" : `<span class="badge red">rc=${c.exit_code}</span>`;
    return `
      <div class="call-card ${active}" data-reviewer="${esc(c.reviewer)}">
        <div class="call-card-top">
          <span class="call-name">${esc(c.reviewer)}</span>
          <span class="badge ${gateBadgeClass(c.verdict)}">${esc(c.verdict || "ERROR")}</span>
        </div>
        <div class="call-meta-row" title="Start: ${esc(c.started_at_local)}&#10;End: ${esc(c.finished_at_local)}">
          <span>${esc(shortTime(c.started_at_local))} → ${esc(shortTime(c.finished_at_local))}</span>
          <span>${Number(c.elapsed_s || 0).toFixed(2)}s</span>
        </div>
        <div class="call-meta-row">
          <span>${esc(c.num_turns_cli || c.turn_count || 0)} turns · ${esc(c.total_tool_calls ?? 0)} tools</span>
          <span>$${Number(c.cost_usd || 0).toFixed(4)}</span>
        </div>
        <div class="call-meta-row">
          <span>Findings: ${esc(c.findings_count ?? 0)}</span>
          ${rcBadge}
        </div>
        <div class="tool-pills">${pills || '<span class="tool-pill">no tools</span>'}</div>
      </div>
    `;
  }).join("");

  el.querySelectorAll(".call-card").forEach(card => {
    card.addEventListener("click", () => selectCall(card.dataset.reviewer));
  });
}

async function selectCall(reviewer) {
  state.reviewer = reviewer;
  renderCallsList();
  state.callDetail = await fetchJson(`/api/runs/${encodeURIComponent(state.runId)}/${encodeURIComponent(reviewer)}`);
  const parsed = state.callDetail.parsed || {};
  // Default right pane to final result event
  if (parsed.result_event_index !== null && parsed.result_event_index !== undefined) {
    selectEventForRight(parsed.result_event_index, `Event #${parsed.result_event_index} — Final Result`);
  } else {
    state.selectedLabel = "Call Meta";
    state.selectedData = state.callDetail.meta;
    state.selectedEventIdx = null;
  }
  renderTimeline();
  renderRightPane();
}

function selectEventForRight(eventIdx, label) {
  const events = state.callDetail?.raw_events || [];
  state.selectedEventIdx = String(eventIdx);
  state.selectedLabel = label;
  const idxList = String(eventIdx).split(",").map(s => Number(s.trim())).filter(n => !Number.isNaN(n) && n >= 0 && n < events.length);
  if (idxList.length === 1) {
    state.selectedData = events[idxList[0]];
  } else if (idxList.length > 1) {
    state.selectedData = idxList.map(i => events[i]);
  } else {
    state.selectedData = null;
  }
  state.rightMode = "selected";
  updateRightTabs();
  renderRightPane();
  document.querySelectorAll("[data-event-card]").forEach(el => {
    el.classList.toggle("selected-event", String(el.dataset.eventCard) === String(eventIdx));
  });
}

function renderTimeline() {
  const d = state.callDetail;
  if (!d) return;
  const meta = d.meta || {};
  const parsed = d.parsed || {};
  document.getElementById("centerTitle").textContent = `${d.reviewer.toUpperCase()} — Turn-by-Turn Trace`;
  document.getElementById("centerTiming").textContent =
    `${meta.started_display || ""} (${Number(meta.elapsed_s || 0).toFixed(2)}s)`;

  const parts = [];

  // Filter Bar
  parts.push(`
    <div class="filter-bar">
      <button class="filter-btn ${state.filter === "all" ? "active" : ""}" data-filter="all">All Events</button>
      <button class="filter-btn ${state.filter === "tools" ? "active" : ""}" data-filter="tools">Tool Calls Only</button>
      <button class="filter-btn ${state.filter === "result" ? "active" : ""}" data-filter="result">Final Result Only</button>
    </div>
  `);

  // Call Input Card (collapsible details inside)
  if (state.filter === "all") {
    parts.push(`
      <div class="card">
        <div class="card-head" id="inputCardHead">
          <div class="card-title">📥 Call Input & Timestamps</div>
          <div class="card-sub">exit_code=${esc(meta.exit_code)} · ${esc(parsed.event_count ?? 0)} JSON events</div>
        </div>
        <div class="card-body">
          <div class="kv-grid">
            <div class="kv-k">Started (Local)</div><div class="kv-v">${esc(meta.started_at_local)}</div>
            <div class="kv-k">Finished (Local)</div><div class="kv-v">${esc(meta.finished_at_local)}</div>
            <div class="kv-k">Started (UTC)</div><div class="kv-v">${esc(meta.started_at_utc)}</div>
            <div class="kv-k">Model</div><div class="kv-v">${esc(meta.model_resolved || meta.model_requested)}</div>
            <div class="kv-k">CLI Command</div><div class="kv-v">${esc((meta.command_display || []).join(" "))}</div>
          </div>
          <div style="margin-top:8px;display:flex;flex-direction:column;gap:6px;">
            <details>
              <summary>View Input Prompt (reviewers/${esc(d.reviewer)}.md — ${d.prompt.length} chars)</summary>
              <div class="code-box" style="margin-top:6px;">${esc(d.prompt)}</div>
            </details>
            <details>
              <summary>View Input JSON Schema (review-schema.json)</summary>
              <div class="code-box" style="margin-top:6px;">${esc(JSON.stringify(d.schema, null, 2))}</div>
            </details>
          </div>
        </div>
      </div>
    `);
  }

  // System Init Event
  if (state.filter === "all" && parsed.init) {
    const init = parsed.init;
    const initIdx = parsed.init_event_index;
    const selCls = state.selectedEventIdx === initIdx ? "selected-event" : "";
    parts.push(`
      <div class="card ${selCls}" data-event-card="${initIdx}">
        <div class="card-head" data-inspect-idx="${initIdx}" data-inspect-label="Event #${initIdx} — System Init">
          <div class="card-title">⚙️ System Init <span class="badge blue">${esc(init.model || "")}</span></div>
          <div class="card-sub">event #${initIdx} · click for raw JSON</div>
        </div>
        <div class="card-body">
          <div class="kv-grid">
            <div class="kv-k">Claude Version</div><div class="kv-v">${esc(init.claude_code_version || "n/a")}</div>
            <div class="kv-k">Permission Mode</div><div class="kv-v">${esc(init.permissionMode || "n/a")}</div>
            <div class="kv-k">Available Tools</div><div class="kv-v">${esc((init.tools || []).join(", "))}</div>
          </div>
        </div>
      </div>
    `);
  }

  // Turns (grouped by message_id into logical API turns)
  const turns = parsed.turns || [];
  if (state.filter !== "result") {
    for (const t of turns) {
      if (state.filter === "tools" && (!t.tool_calls || !t.tool_calls.length)) continue;
      const evIndices = (t.event_indices && t.event_indices.length) ? t.event_indices : [t.event_index];
      const idxKey = evIndices.join(",");
      const evLabel = evIndices.length > 1 ? `events #${evIndices.join(", #")}` : `event #${evIndices[0]}`;
      const selCls = String(state.selectedEventIdx) === idxKey ? "selected-event" : "";
      const u = t.usage || {};
      const tokStr = `in=${u.input_tokens ?? 0} · cache_create=${u.cache_creation_input_tokens ?? 0} · cache_read=${u.cache_read_input_tokens ?? 0} · out=${u.output_tokens ?? 0}`;

      let bodyHtml = "";
      for (const th of (t.thinkings || [])) {
        if (th.trim()) bodyHtml += `<div class="thinking-text"><strong>Thinking:</strong>\n${esc(th)}</div>`;
      }
      for (const txt of (t.texts || [])) {
        if (txt.trim()) bodyHtml += `<div class="assistant-text">${esc(txt)}</div>`;
      }
      for (const tc of (t.tool_calls || [])) {
        const target = summarizeToolInput(tc.name, tc.input);
        const res = tc.result;
        const callBtn = tc.event_index !== undefined && tc.event_index !== null
          ? `<button class="inspect-mini-btn" data-inspect-idx="${tc.event_index}" data-inspect-label="Event #${tc.event_index} — tool_use (${esc(tc.name)})" style="padding:2px 7px;font-size:11px;">Raw Call JSON</button>`
          : "";
        let resHtml = `<div class="tool-result-box"><div class="tool-result-head"><span>No paired tool_result recorded</span></div></div>`;
        if (res) {
          const errBadge = res.is_error ? '<span class="badge red">ERROR</span>' : '<span class="badge green">OK</span>';
          const resIdx = res.event_index;
          resHtml = `
            <div class="tool-result-box">
              <div class="tool-result-head">
                <span>← <strong>tool_result</strong> ${errBadge} · ${res.line_count} lines · ${res.size_chars} chars</span>
                <button class="inspect-mini-btn" data-inspect-idx="${resIdx}" data-inspect-label="Event #${resIdx} — tool_result (${esc(tc.name)})" style="padding:2px 7px;font-size:11px;">Raw Result JSON</button>
              </div>
              <details>
                <summary>Show tool output (${res.line_count} lines)</summary>
                <div class="code-box" style="margin-top:5px;">${esc(res.content)}</div>
              </details>
            </div>
          `;
        }
        bodyHtml += `
          <div class="tool-block">
            <div class="tool-head">
              <div><span class="tool-name">🔧 ${esc(tc.name)}</span> <span class="tool-target" title="${esc(target)}">${esc(target)}</span></div>
              <div style="display:flex;align-items:center;gap:6px;">
                <span class="card-sub">${esc(tc.id)}</span>
                ${callBtn}
              </div>
            </div>
            <div class="code-box">${esc(JSON.stringify(tc.input, null, 2))}</div>
            ${resHtml}
          </div>
        `;
      }

      const stopLabel = t.stop_reason || (t.tool_calls && t.tool_calls.length ? "tool_use" : "turn");
      parts.push(`
        <div class="card ${selCls}" data-event-card="${idxKey}">
          <div class="card-head" data-inspect-idx="${idxKey}" data-inspect-label="Turn ${t.turn_number} (${evLabel})">
            <div class="card-title">🤖 Turn ${t.turn_number} <span class="badge">${esc(stopLabel)}</span></div>
            <div class="card-sub">${esc(evLabel)} · ${esc(tokStr)}</div>
          </div>
          <div class="card-body">${bodyHtml || '<span class="card-sub">Empty turn content</span>'}</div>
        </div>
      `);
    }
  }

  // Final Result Card
  if (parsed.result) {
    const res = parsed.result;
    const rIdx = parsed.result_event_index;
    const selCls = state.selectedEventIdx === rIdx ? "selected-event" : "";
    const structured = res.structured_output || {};
    const findings = structured.findings || [];
    const usage = res.usage || {};
    const denials = res.permission_denials || [];

    let findingsHtml = '<div class="card-sub" style="margin-top:8px;">No findings reported.</div>';
    if (findings.length) {
      findingsHtml = `
        <table class="findings">
          <thead><tr><th>Severity</th><th>Rule</th><th>Location</th><th>Issue & Suggested Fix</th></tr></thead>
          <tbody>
            ${findings.map(f => `
              <tr>
                <td><span class="badge ${gateBadgeClass(f.severity)}">${esc(f.severity)}</span></td>
                <td><code>${esc(f.rule_id)}</code></td>
                <td><code>${esc(f.file)}:${esc(f.line)}</code></td>
                <td><div>${esc(f.issue)}</div><div style="color:var(--muted);margin-top:4px;">Fix: ${esc(f.fix)}</div></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `;
    }

    parts.push(`
      <div class="card ${selCls}" data-event-card="${rIdx}">
        <div class="card-head" data-inspect-idx="${rIdx}" data-inspect-label="Event #${rIdx} — Final Result">
          <div class="card-title">✅ Final Result <span class="badge ${gateBadgeClass(structured.verdict)}">${esc(structured.verdict || res.subtype || "result")}</span></div>
          <div class="card-sub">event #${rIdx} · $${Number(res.total_cost_usd || 0).toFixed(4)} · ${esc(res.num_turns ?? 0)} turns</div>
        </div>
        <div class="card-body">
          <div style="margin-bottom:8px;"><strong>Summary:</strong> ${esc(structured.summary || res.result || "")}</div>
          <div class="kv-grid">
            <div class="kv-k">Input Tokens</div><div class="kv-v">${esc(usage.input_tokens ?? 0)}</div>
            <div class="kv-k">Cache Create</div><div class="kv-v">${esc(usage.cache_creation_input_tokens ?? 0)}</div>
            <div class="kv-k">Cache Read</div><div class="kv-v">${esc(usage.cache_read_input_tokens ?? 0)}</div>
            <div class="kv-k">Output Tokens</div><div class="kv-v">${esc(usage.output_tokens ?? 0)}</div>
            <div class="kv-k">Permission Denials</div><div class="kv-v">${denials.length ? esc(JSON.stringify(denials)) : "0 (read-only sandbox respected)"}</div>
          </div>
          ${findingsHtml}
        </div>
      </div>
    `);
  }

  const pane = document.getElementById("timelinePane");
  pane.innerHTML = parts.join("");

  pane.querySelectorAll(".filter-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      state.filter = btn.dataset.filter;
      renderTimeline();
    });
  });
  pane.querySelectorAll("[data-inspect-idx]").forEach(el => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      selectEventForRight(el.dataset.inspectIdx, el.dataset.inspectLabel);
    });
  });
}

function updateRightTabs() {
  document.querySelectorAll(".json-tab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.mode === state.rightMode);
  });
}

function getRightText() {
  const d = state.callDetail;
  if (!d) return { title: "Raw JSON Inspector", text: "No call selected." };
  if (state.rightMode === "selected") {
    return {
      title: state.selectedLabel || "Selected Event",
      text: state.selectedData !== null ? JSON.stringify(state.selectedData, null, 2) : "No event selected.",
    };
  }
  if (state.rightMode === "ndjson") {
    return { title: `Full raw-stdout.ndjson (${(d.raw_events || []).length} lines)`, text: d.raw_ndjson || "(empty)" };
  }
  if (state.rightMode === "meta") {
    return { title: "call-meta.json", text: JSON.stringify(d.meta || {}, null, 2) };
  }
  if (state.rightMode === "prompt") {
    return { title: `input-prompt.md (${d.reviewer})`, text: d.prompt || "(empty)" };
  }
  if (state.rightMode === "schema") {
    return { title: "input-schema.json", text: JSON.stringify(d.schema || {}, null, 2) };
  }
  if (state.rightMode === "stderr") {
    return { title: "raw-stderr.txt", text: d.stderr || "(empty — zero stderr output)" };
  }
  return { title: "Raw JSON Inspector", text: "" };
}

function renderRightPane() {
  const { title, text } = getRightText();
  document.getElementById("rightTitle").textContent = title;
  const query = document.getElementById("jsonSearch").value.trim();
  const pre = document.getElementById("jsonView");
  if (!query) {
    pre.textContent = text;
    return;
  }
  const escaped = esc(text);
  const safeQuery = query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const regex = new RegExp(safeQuery, "gi");
  pre.innerHTML = escaped.replace(regex, m => `<mark class="hl">${m}</mark>`);
}

document.getElementById("runSelect").addEventListener("change", (e) => {
  if (e.target.value) selectRun(e.target.value);
});
document.getElementById("refreshBtn").addEventListener("click", () => loadRuns(true));
document.querySelectorAll(".json-tab").forEach(btn => {
  btn.addEventListener("click", () => {
    state.rightMode = btn.dataset.mode;
    updateRightTabs();
    renderRightPane();
  });
});
document.getElementById("jsonSearch").addEventListener("input", renderRightPane);
document.getElementById("copyJsonBtn").addEventListener("click", async () => {
  const { text } = getRightText();
  try {
    await navigator.clipboard.writeText(text);
    const btn = document.getElementById("copyJsonBtn");
    btn.textContent = "Copied!";
    setTimeout(() => (btn.textContent = "Copy"), 1200);
  } catch (_) {}
});

loadRuns(false).catch(err => {
  document.getElementById("callsList").innerHTML = `<div class="empty">Error loading runs: ${esc(err.message)}</div>`;
});
</script>
</body>
</html>
"""


class TraceHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # Keep console clean

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str, status: int = HTTPStatus.OK) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            self._send_html(HTML_PAGE)
            return

        if path == "/api/runs":
            self._send_json({"runs": list_runs()})
            return

        if path.startswith("/api/runs/"):
            parts = [unquote(p) for p in path[len("/api/runs/"):].split("/") if p]
            if len(parts) == 1:
                detail = get_run_detail(parts[0])
                if detail is None:
                    self._send_json({"error": "Run not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(detail)
                return
            if len(parts) == 2:
                call_detail = get_call_detail(parts[0], parts[1])
                if call_detail is None:
                    self._send_json({"error": "Call trace not found"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(call_detail)
                return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the Project 3 Claude CLI Trace Inspector GUI.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8770, help="Port to serve on (default: 8770)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), TraceHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"Claude CLI Trace Inspector running at {url}")
    print(f"Reading traces from: {TRACES_DIR}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Trace Inspector.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
