from __future__ import annotations


def render_dashboard_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>PUSH AI Dashboard</title>
  <style>
    :root {
      --bg: #0b1220;
      --panel: #101b31;
      --panel-alt: #15233f;
      --line: rgba(255,255,255,0.08);
      --text: #e7edf9;
      --muted: #9fb0d1;
      --accent: #44d7b6;
      --accent-strong: #1da98b;
      --danger: #f17b72;
      --warning: #f4c15d;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", sans-serif;
      background:
        radial-gradient(circle at top left, rgba(68, 215, 182, 0.12), transparent 35%),
        radial-gradient(circle at top right, rgba(87, 131, 255, 0.12), transparent 30%),
        linear-gradient(180deg, #08101d, #0c1426 45%, #09101b);
      color: var(--text);
      min-height: 100vh;
    }

    .shell {
      width: min(1280px, calc(100vw - 32px));
      margin: 24px auto;
      display: grid;
      gap: 16px;
    }

    .hero, .panel {
      background: linear-gradient(180deg, rgba(21,35,63,0.95), rgba(10,17,30,0.96));
      border: 1px solid var(--line);
      border-radius: 20px;
      padding: 20px;
      box-shadow: 0 18px 60px rgba(0,0,0,0.28);
    }

    .hero {
      display: grid;
      gap: 10px;
    }

    .eyebrow {
      color: var(--accent);
      font-size: 12px;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      font-weight: 700;
    }

    h1, h2 {
      margin: 0;
      font-weight: 700;
    }

    p {
      margin: 0;
      color: var(--muted);
      line-height: 1.5;
    }

    .cards {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
    }

    .card {
      background: rgba(255,255,255,0.03);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 16px;
    }

    .label {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: var(--muted);
      margin-bottom: 8px;
    }

    .value {
      font-size: 28px;
      font-weight: 700;
    }

    .grid {
      display: grid;
      grid-template-columns: 1.15fr 0.85fr;
      gap: 16px;
    }

    .stack {
      display: grid;
      gap: 16px;
    }

    .toolbar, .controls {
      display: grid;
      gap: 12px;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      align-items: end;
    }

    .controls.two {
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    }

    label {
      display: grid;
      gap: 8px;
      color: var(--muted);
      font-size: 13px;
    }

    input, select, button {
      border-radius: 12px;
      border: 1px solid rgba(255,255,255,0.08);
      padding: 12px 14px;
      background: rgba(255,255,255,0.04);
      color: var(--text);
      font-size: 14px;
    }

    button {
      cursor: pointer;
      background: linear-gradient(135deg, var(--accent), var(--accent-strong));
      color: #04110e;
      font-weight: 700;
    }

    button.secondary {
      background: rgba(255,255,255,0.06);
      color: var(--text);
    }

    button.danger {
      background: linear-gradient(135deg, #ff8d7d, var(--danger));
      color: #250705;
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
    }

    th, td {
      text-align: left;
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
      vertical-align: top;
    }

    th {
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 10px;
      border-radius: 999px;
      background: rgba(68, 215, 182, 0.12);
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
    }

    .pill.green {
      background: rgba(68, 215, 182, 0.12);
      color: var(--accent);
    }

    .pill.yellow {
      background: rgba(244, 193, 93, 0.16);
      color: var(--warning);
    }

    .pill.red {
      background: rgba(241, 123, 114, 0.16);
      color: var(--danger);
    }

    .traffic {
      display: inline-flex;
      gap: 10px;
      align-items: center;
      padding: 10px 14px;
      border-radius: 999px;
      background: rgba(255,255,255,0.03);
      border: 1px solid var(--line);
    }

    .light {
      width: 16px;
      height: 16px;
      border-radius: 50%;
      background: rgba(255,255,255,0.08);
      box-shadow: inset 0 0 0 1px rgba(255,255,255,0.04);
    }

    .light.active.green {
      background: var(--accent);
      box-shadow: 0 0 20px rgba(68, 215, 182, 0.5);
    }

    .light.active.yellow {
      background: var(--warning);
      box-shadow: 0 0 20px rgba(244, 193, 93, 0.45);
    }

    .light.active.red {
      background: var(--danger);
      box-shadow: 0 0 20px rgba(241, 123, 114, 0.45);
    }

    .promotion-grid {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 16px;
      align-items: center;
    }

    .promotion-score {
      font-size: 42px;
      font-weight: 700;
      line-height: 1;
    }

    .promotion-meta {
      display: grid;
      gap: 10px;
      margin-top: 14px;
    }

    .promotion-stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
      gap: 10px;
    }

    .mini-card {
      background: rgba(255,255,255,0.03);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px;
    }

    .mini {
      font-size: 12px;
      color: var(--muted);
      line-height: 1.45;
    }

    .empty-state {
      color: var(--muted);
      font-size: 14px;
      padding: 8px 0;
    }

    .bars {
      display: grid;
      gap: 8px;
      margin-top: 12px;
    }

    .bar-row {
      display: grid;
      grid-template-columns: 48px 1fr 48px;
      gap: 10px;
      align-items: center;
      font-size: 13px;
      color: var(--muted);
    }

    .bar-track {
      height: 10px;
      border-radius: 999px;
      overflow: hidden;
      background: rgba(255,255,255,0.05);
    }

    .bar-fill {
      height: 100%;
      border-radius: 999px;
      background: linear-gradient(90deg, #4ad4b5, #85b7ff);
    }

    .streak-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 10px;
      margin-top: 12px;
    }

    .status {
      min-height: 20px;
      color: var(--muted);
      font-size: 13px;
    }

    .mono {
      font-family: Consolas, monospace;
      font-size: 12px;
      word-break: break-all;
      color: var(--muted);
    }

    @media (max-width: 960px) {
      .grid {
        grid-template-columns: 1fr;
      }
    }
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <div class="eyebrow">PUSH AI Local Dashboard</div>
      <h1>Calibration, hit rate, latency and profile persistence</h1>
      <p>This panel is optional and secondary. The main integration path remains your own system consuming the PUSH AI engine or API.</p>
      <div class="status" id="status">Loading dashboard...</div>
    </section>

    <section class="cards" id="cards"></section>

    <section class="grid">
      <div class="stack">
        <section class="panel">
          <div class="eyebrow">Profiles</div>
          <h2>Active table profile</h2>
          <div class="controls two" style="margin-top: 16px;">
            <label>
              Table ID
              <input id="tableId" placeholder="main-table" />
            </label>
            <label>
              Auto persist
              <select id="autoPersist">
                <option value="true">Enabled</option>
                <option value="false">Disabled</option>
              </select>
            </label>
          </div>
          <div class="toolbar" style="margin-top: 12px;">
            <button onclick="loadProfile()">Load or Create</button>
            <button class="secondary" onclick="saveProfile()">Save Active</button>
            <button class="danger" onclick="resetSession()">Reset Session</button>
            <button class="secondary" onclick="refreshDashboard()">Refresh</button>
          </div>
          <p style="margin-top: 14px;">Storage path</p>
          <div class="mono" id="storagePath"></div>
        </section>

        <section class="panel">
          <div class="eyebrow">Strategies</div>
          <h2>Weights and hit rate</h2>
          <div style="overflow:auto; margin-top: 12px;">
            <table>
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Weight</th>
                  <th>Eval</th>
                  <th>Hits</th>
                  <th>Hit rate</th>
                  <th>Coverage</th>
                  <th>Last delta</th>
                </tr>
              </thead>
              <tbody id="strategyRows"></tbody>
            </table>
          </div>
        </section>

        <section class="panel">
          <div class="eyebrow">Calibration</div>
          <h2>Confidence buckets</h2>
          <div style="overflow:auto; margin-top: 12px;">
            <table>
              <thead>
                <tr>
                  <th>Bucket</th>
                  <th>Count</th>
                  <th>Hits</th>
                  <th>Hit rate</th>
                  <th>Expected</th>
                  <th>Delta</th>
                </tr>
              </thead>
              <tbody id="calibrationRows"></tbody>
            </table>
          </div>
        </section>

        <section class="panel">
          <div class="eyebrow">Distribution</div>
          <h2>Number density</h2>
          <div id="distributionBars" class="bars"></div>
        </section>

        <section class="panel">
          <div class="eyebrow">Streaks</div>
          <h2>Live streak snapshot</h2>
          <div id="streakSummary" class="streak-grid"></div>
        </section>
      </div>

      <div class="stack">
        <section class="panel">
          <div class="eyebrow">Config</div>
          <h2>Engine tuning</h2>
          <div class="controls two" style="margin-top: 16px;">
            <label>
              Variant
              <select id="variant">
                <option value="european">European</option>
                <option value="american">American</option>
              </select>
            </label>
            <label>
              Learning rate
              <input id="learningRate" type="number" step="0.01" min="0.001" />
            </label>
            <label>
              Max history
              <input id="maxHistory" type="number" step="1" min="16" />
            </label>
            <label>
              Strategy mode
              <select id="strategySelectionMode">
                <option value="all">All</option>
                <option value="adaptive">Adaptive</option>
              </select>
            </label>
            <label>
              Max active strategies
              <input id="maxActiveStrategies" type="number" step="1" min="1" />
            </label>
            <label>
              Max confidence cap
              <input id="maxConfidenceCap" type="number" step="0.01" min="0.5" max="0.99" />
            </label>
            <label>
              Hybrid scorer
              <select id="hybridModelEnabled">
                <option value="false">Disabled</option>
                <option value="true">Enabled</option>
              </select>
            </label>
            <label>
              Neural network
              <select id="neuralNetworkEnabled">
                <option value="true">Enabled</option>
                <option value="false">Disabled</option>
              </select>
            </label>
            <label>
              Dataset path
              <input id="datasetPath" placeholder=".push_ai/datasets/table.jsonl" />
            </label>
            <label>
              Dataset recorder
              <select id="datasetRecording">
                <option value="false">Disabled</option>
                <option value="true">Enabled</option>
              </select>
            </label>
          </div>
          <div class="toolbar" style="margin-top: 12px;">
            <button onclick="saveConfig()">Apply config</button>
          </div>
        </section>

        <section class="panel">
          <div class="eyebrow">Promotion gate</div>
          <h2>Production readiness</h2>
          <div id="promotionPanel" style="margin-top: 16px;"></div>
        </section>

        <section class="panel">
          <div class="eyebrow">Performance</div>
          <h2>Latency trace</h2>
          <p id="latencyTrace" class="mono" style="margin-top: 12px;"></p>
        </section>

        <section class="panel">
          <div class="eyebrow">Neural core</div>
          <h2>Online neural network</h2>
          <div id="neuralPanel" style="margin-top: 12px;"></div>
        </section>

        <section class="panel">
          <div class="eyebrow">Benchmark</div>
          <h2>Per-strategy latency</h2>
          <div style="overflow:auto; margin-top: 12px;">
            <table>
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th>Count</th>
                  <th>Avg ms</th>
                  <th>P95 ms</th>
                  <th>Max ms</th>
                </tr>
              </thead>
              <tbody id="benchmarkRows"></tbody>
            </table>
          </div>
        </section>

        <section class="panel">
          <div class="eyebrow">Promotion history</div>
          <h2>Recent calibration decisions</h2>
          <div style="overflow:auto; margin-top: 12px;">
            <table>
              <thead>
                <tr>
                  <th>Recorded</th>
                  <th>Mode</th>
                  <th>Decision</th>
                  <th>Score</th>
                  <th>Applied</th>
                  <th>Calibration delta</th>
                </tr>
              </thead>
              <tbody id="promotionRows"></tbody>
            </table>
          </div>
        </section>

        <section class="panel">
          <div class="eyebrow">Profiles on disk</div>
          <h2>Saved sessions</h2>
          <div id="profilesList" style="display:grid; gap:10px; margin-top: 12px;"></div>
        </section>
      </div>
    </section>
  </main>

  <script>
    async function api(path, options = {}) {
      const response = await fetch(path, {
        headers: { "Content-Type": "application/json" },
        ...options
      });
      if (!response.ok) {
        const body = await response.text();
        throw new Error(body || `Request failed: ${response.status}`);
      }
      const contentType = response.headers.get("content-type") || "";
      return contentType.includes("application/json") ? response.json() : response.text();
    }

    function pct(value) {
      return `${(value * 100).toFixed(1)}%`;
    }

    function score(value) {
      if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return "N/A";
      }
      return Number(value).toFixed(1);
    }

    function formatDate(value) {
      if (!value) {
        return "N/A";
      }
      const parsed = new Date(value);
      return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
    }

    function titleCase(value) {
      return String(value || "")
        .split(/[_\\s-]+/)
        .filter(Boolean)
        .map(part => part.charAt(0).toUpperCase() + part.slice(1))
        .join(" ");
    }

    function setStatus(message, tone = "info") {
      const status = document.getElementById("status");
      status.textContent = message;
      status.style.color = tone === "error" ? "var(--danger)" : tone === "warn" ? "var(--warning)" : "var(--muted)";
    }

    function renderCards(metrics) {
      const latestPromotion = metrics.promotion.latest;
      const cards = [
        { label: "Active table", value: metrics.table_id },
        { label: "Variant", value: titleCase(metrics.config.variant || metrics.variant || "european") },
        { label: "History size", value: metrics.session.history_size },
        { label: "Avg latency", value: `${metrics.performance.average_processing_ms} ms` },
        { label: "P95 latency", value: `${metrics.performance.p95_processing_ms} ms` },
        { label: "Top hit rate", value: pct(metrics.quality.top_prediction_hit_rate) },
        { label: "Promotion score", value: latestPromotion ? score(latestPromotion.score) : "N/A" },
        { label: "Promotion gate", value: latestPromotion ? titleCase(latestPromotion.decision) : "No data" },
        { label: "Neural net", value: metrics.neural.enabled ? "Enabled" : "Disabled" },
        { label: "Analyses", value: metrics.performance.analysis_count }
      ];

      document.getElementById("cards").innerHTML = cards.map(card => `
        <article class="card">
          <div class="label">${card.label}</div>
          <div class="value">${card.value}</div>
        </article>
      `).join("");
    }

    function renderStrategyRows(rows) {
      document.getElementById("strategyRows").innerHTML = rows.map(row => `
        <tr>
          <td>${row.strategy}</td>
          <td>${row.weight}</td>
          <td>${row.evaluations}</td>
          <td>${row.hits}</td>
          <td>${pct(row.hit_rate)}</td>
          <td>${pct(row.avg_coverage || 0)}</td>
          <td>${row.last_delta}</td>
        </tr>
      `).join("");
    }

    function renderCalibrationRows(rows) {
      document.getElementById("calibrationRows").innerHTML = rows.map(row => `
        <tr>
          <td><span class="pill">${row.bucket}</span></td>
          <td>${row.count}</td>
          <td>${row.hits}</td>
          <td>${pct(row.hit_rate)}</td>
          <td>${pct(row.expected_midpoint)}</td>
          <td>${row.delta}</td>
        </tr>
      `).join("");
    }

    function renderPromotionPanel(promotion) {
      const latest = promotion.latest;
      if (!latest) {
        document.getElementById("promotionPanel").innerHTML = `
          <div class="empty-state">No calibration promotion has been recorded for this profile yet.</div>
        `;
        return;
      }

      const reasons = (latest.reasons || []).map(reason => `<div class="mini">- ${reason}</div>`).join("");
      document.getElementById("promotionPanel").innerHTML = `
        <div class="promotion-grid">
          <div>
            <div class="label">Latest score</div>
            <div class="promotion-score">${score(latest.score)}</div>
            <div style="margin-top: 10px; display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
              <span class="pill ${latest.semaphore}">${titleCase(latest.decision)}</span>
              <span class="pill">${titleCase(latest.selected_mode)}</span>
              <span class="mini">Recorded ${formatDate(latest.recorded_at)}</span>
            </div>
          </div>
          <div class="traffic" aria-label="Promotion semaphore">
            <span class="light ${latest.semaphore === "red" ? `active red` : ``}"></span>
            <span class="light ${latest.semaphore === "yellow" ? `active yellow` : ``}"></span>
            <span class="light ${latest.semaphore === "green" ? `active green` : ``}"></span>
          </div>
        </div>
        <div class="promotion-meta">
          <div class="promotion-stats">
            <div class="mini-card">
              <div class="label">History</div>
              <div class="value" style="font-size:22px;">${latest.history_size}</div>
            </div>
            <div class="mini-card">
              <div class="label">Validation rounds</div>
              <div class="value" style="font-size:22px;">${latest.validation_rounds}</div>
            </div>
            <div class="mini-card">
              <div class="label">Applied</div>
              <div class="value" style="font-size:22px;">${latest.applied ? "Yes" : "No"}</div>
            </div>
            <div class="mini-card">
              <div class="label">Average score</div>
              <div class="value" style="font-size:22px;">${score(promotion.summary.average_score)}</div>
            </div>
          </div>
          <div class="mini">${latest.reason || "No mode-selection note available."}</div>
          <div>${reasons || `<div class="mini">No promotion notes recorded.</div>`}</div>
          <div class="mini">
            Totals: promote ${promotion.summary.promote_count} | review ${promotion.summary.review_count} | hold ${promotion.summary.hold_count} | applied ${promotion.summary.applied_count}
          </div>
        </div>
      `;
    }

    function renderPromotionRows(rows) {
      if (!rows.length) {
        document.getElementById("promotionRows").innerHTML = `
          <tr><td colspan="6" class="empty-state">No promotion history recorded yet.</td></tr>
        `;
        return;
      }

      document.getElementById("promotionRows").innerHTML = rows.map(row => `
        <tr>
          <td>${formatDate(row.recorded_at)}</td>
          <td>${titleCase(row.selected_mode)}</td>
          <td><span class="pill ${row.semaphore}">${titleCase(row.decision)}</span></td>
          <td>${score(row.score)}</td>
          <td>${row.applied ? "Yes" : "No"}</td>
          <td>${row.top_calibration_error_delta}</td>
        </tr>
      `).join("");
    }

    function renderDistribution(distribution) {
      const top = (distribution.top_numbers || []).slice(0, 10);
      const maxHits = Math.max(...top.map(item => item.hits), 1);
      document.getElementById("distributionBars").innerHTML = top.map(item => `
        <div class="bar-row">
          <span>${item.display}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${(item.hits / maxHits) * 100}%"></div></div>
          <span>${item.hits}</span>
        </div>
      `).join("") || `<div class="empty-state">No distribution data yet.</div>`;
    }

    function renderStreaks(streaks) {
      const rows = Object.entries(streaks.current_streaks || {}).map(([key, value]) => `
        <article class="mini-card">
          <div class="label">${titleCase(key)}</div>
          <div class="value" style="font-size:22px;">${value.value || "None"}</div>
          <div class="mini">Length ${value.length || 0}</div>
        </article>
      `);
      rows.push(`
        <article class="mini-card">
          <div class="label">Dominant</div>
          <div class="value" style="font-size:22px;">${titleCase(streaks.dominant_streak?.category || "none")}</div>
          <div class="mini">${streaks.dominant_streak?.value || "None"} | ${streaks.dominant_streak?.length || 0}</div>
        </article>
      `);
      document.getElementById("streakSummary").innerHTML = rows.join("");
    }

    function renderBenchmark(rows) {
      document.getElementById("benchmarkRows").innerHTML = rows.map(row => `
        <tr>
          <td>${row.strategy}</td>
          <td>${row.count}</td>
          <td>${row.average_ms}</td>
          <td>${row.p95_ms}</td>
          <td>${row.max_ms}</td>
        </tr>
      `).join("") || `<tr><td colspan="5" class="empty-state">No benchmark data yet.</td></tr>`;
    }

    function renderNeuralPanel(neural) {
      const topStrategies = (neural.strategies || []).slice(0, 5);
      document.getElementById("neuralPanel").innerHTML = `
        <div class="promotion-stats">
          <div class="mini-card">
            <div class="label">Status</div>
            <div class="value" style="font-size:22px;">${neural.enabled ? "Online" : "Standby"}</div>
          </div>
          <div class="mini-card">
            <div class="label">Blend ratio</div>
            <div class="value" style="font-size:22px;">${score(neural.blend_ratio * 100)}</div>
          </div>
          <div class="mini-card">
            <div class="label">Training steps</div>
            <div class="value" style="font-size:22px;">${neural.total_training_steps}</div>
          </div>
          <div class="mini-card">
            <div class="label">Trained strategies</div>
            <div class="value" style="font-size:22px;">${neural.trained_strategies}</div>
          </div>
        </div>
        <div style="overflow:auto; margin-top: 14px;">
          <table>
            <thead>
              <tr>
                <th>Strategy</th>
                <th>Steps</th>
                <th>Last prediction</th>
                <th>Last loss</th>
              </tr>
            </thead>
            <tbody>
              ${(topStrategies.map(row => `
                <tr>
                  <td>${row.strategy}</td>
                  <td>${row.training_steps}</td>
                  <td>${row.last_prediction}</td>
                  <td>${row.last_loss}</td>
                </tr>
              `).join("")) || `<tr><td colspan="4" class="empty-state">No neural network state yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      `;
    }

    function renderProfiles(profiles) {
      document.getElementById("profilesList").innerHTML = profiles.map(profile => `
        <article class="card" style="padding:14px;">
          <div style="display:flex; justify-content:space-between; gap:12px; align-items:center;">
            <strong>${profile.table_id}</strong>
            <button class="secondary" onclick="quickLoad('${profile.table_id}')">Load</button>
          </div>
          <p style="margin-top:8px;">History: ${profile.history_size} | Analyses: ${profile.analysis_count}</p>
          <div style="margin-top:8px; display:flex; gap:8px; flex-wrap:wrap;">
            ${profile.promotion_score !== null && profile.promotion_score !== undefined
              ? `<span class="pill ${profile.promotion_semaphore || ""}">${titleCase(profile.promotion_decision)} ${score(profile.promotion_score)}</span>`
              : `<span class="mini">No promotion yet</span>`}
          </div>
          <div class="mono">${profile.path}</div>
        </article>
      `).join("");
    }

    async function refreshDashboard() {
      try {
        const metrics = await api("/v1/dashboard/metrics");
        renderCards(metrics);
        renderStrategyRows(metrics.strategies);
        renderCalibrationRows(metrics.calibration.overall);
        renderPromotionPanel(metrics.promotion);
        renderPromotionRows(metrics.promotion.history);
        renderDistribution(metrics.distribution);
        renderStreaks(metrics.streaks);
        renderBenchmark(metrics.benchmark);
        renderNeuralPanel(metrics.neural);
        renderProfiles(metrics.profile.available_profiles);
        document.getElementById("tableId").value = metrics.table_id;
        document.getElementById("variant").value = metrics.config.variant || metrics.variant || "european";
        document.getElementById("learningRate").value = metrics.config.learning_rate;
        document.getElementById("maxHistory").value = metrics.config.max_history;
        document.getElementById("autoPersist").value = metrics.config.auto_persist ? "true" : "false";
        document.getElementById("strategySelectionMode").value = metrics.config.strategy_selection_mode;
        document.getElementById("maxActiveStrategies").value = metrics.config.max_active_strategies;
        document.getElementById("maxConfidenceCap").value = metrics.config.max_confidence_cap;
        document.getElementById("hybridModelEnabled").value = metrics.config.hybrid_model_enabled ? "true" : "false";
        document.getElementById("neuralNetworkEnabled").value = metrics.config.neural_network_enabled ? "true" : "false";
        document.getElementById("datasetPath").value = metrics.dataset.path || "";
        document.getElementById("datasetRecording").value = metrics.dataset.enabled ? "true" : "false";
        document.getElementById("storagePath").textContent = metrics.profile.storage_path;
        document.getElementById("latencyTrace").textContent = metrics.performance.recent_processing_ms.join(", ") || "No analyses recorded yet.";
        setStatus(`Dashboard synced for table '${metrics.table_id}'.`);
      } catch (error) {
        setStatus(error.message, "error");
      }
    }

    async function loadProfile() {
      const tableId = document.getElementById("tableId").value.trim();
      if (!tableId) {
        setStatus("Type a table id first.", "warn");
        return;
      }
      try {
        await api("/v1/profiles/load", {
          method: "POST",
          body: JSON.stringify({ table_id: tableId, create: true })
        });
        await refreshDashboard();
        setStatus(`Profile '${tableId}' is active.`);
      } catch (error) {
        setStatus(error.message, "error");
      }
    }

    async function quickLoad(tableId) {
      document.getElementById("tableId").value = tableId;
      await loadProfile();
    }

    async function saveProfile() {
      try {
        const tableId = document.getElementById("tableId").value.trim() || null;
        await api("/v1/profiles/save", {
          method: "POST",
          body: JSON.stringify({ table_id: tableId })
        });
        await refreshDashboard();
        setStatus("Active profile saved.");
      } catch (error) {
        setStatus(error.message, "error");
      }
    }

    async function saveConfig() {
      try {
        await api("/v1/config", {
          method: "POST",
          body: JSON.stringify({
            variant: document.getElementById("variant").value,
            learning_rate: Number(document.getElementById("learningRate").value),
            max_history: Number(document.getElementById("maxHistory").value),
            auto_persist: document.getElementById("autoPersist").value === "true",
            strategy_selection_mode: document.getElementById("strategySelectionMode").value,
            max_active_strategies: Number(document.getElementById("maxActiveStrategies").value),
            max_confidence_cap: Number(document.getElementById("maxConfidenceCap").value),
            hybrid_model_enabled: document.getElementById("hybridModelEnabled").value === "true",
            neural_network_enabled: document.getElementById("neuralNetworkEnabled").value === "true",
            dataset_path: document.getElementById("datasetPath").value.trim() || null,
            dataset_recording: document.getElementById("datasetRecording").value === "true"
          })
        });
        await refreshDashboard();
        setStatus("Engine config updated.");
      } catch (error) {
        setStatus(error.message, "error");
      }
    }

    async function resetSession() {
      try {
        await api("/v1/session/reset", {
          method: "POST",
          body: JSON.stringify({ keep_learning_state: true })
        });
        await refreshDashboard();
        setStatus("Session reset. Learned weights were kept.");
      } catch (error) {
        setStatus(error.message, "error");
      }
    }

    refreshDashboard();
  </script>
</body>
</html>"""
