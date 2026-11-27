import { api } from "./api.js";
import { h } from "./dom.js";
import { icon } from "./icons.js";

const SVG_NS = "http://www.w3.org/2000/svg";

const STATUSES = [
  { key: "todo", label: "To Do", color: "#3994f9" },
  { key: "in_progress", label: "In Progress", color: "#8b5cf6" },
  { key: "in_review", label: "In Review", color: "#f9b052" },
  { key: "done", label: "Done", color: "#2dd693" },
];

const PRIORITIES = [
  { key: "urgent", label: "Urgent", color: "#f4577a" },
  { key: "high", label: "High", color: "#f9b052" },
  { key: "medium", label: "Medium", color: "#3994f9" },
  { key: "low", label: "Low", color: "#2dd693" },
];

function svgEl(name, attrs = {}) {
  const el = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  return el;
}

function statCard({ tone, iconName, label, value, sub, subTone }) {
  return h("div", { class: "card stat-card" },
    h("div", { class: `stat-icon tone-${tone}` }, icon(iconName, 24)),
    h("div", { class: "stat-label" }, label),
    h("div", { class: "stat-value" }, value),
    h("div", { class: `stat-sub ${subTone || ""}` }, sub),
  );
}

function donutChart(byStatus, total) {
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const svg = svgEl("svg", {
    class: "donut", viewBox: "0 0 140 140", width: 190, height: 190,
    role: "img", "aria-label": `${total} tasks by status`,
  });
  svg.append(svgEl("circle", {
    cx: 70, cy: 70, r: radius, fill: "none", stroke: "rgba(255,255,255,0.07)", "stroke-width": 16,
  }));
  let offset = 0;
  if (total > 0) {
    for (const status of STATUSES) {
      const value = byStatus[status.key];
      if (!value) continue;
      const length = (value / total) * circumference;
      svg.append(svgEl("circle", {
        cx: 70, cy: 70, r: radius, fill: "none", stroke: status.color, "stroke-width": 16,
        "stroke-dasharray": `${length} ${circumference - length}`,
        "stroke-dashoffset": -offset,
        transform: "rotate(-90 70 70)",
      }));
      offset += length;
    }
  }
  const totalText = svgEl("text", { x: 70, y: 74, class: "donut-total" });
  totalText.textContent = String(total);
  const caption = svgEl("text", { x: 70, y: 92, class: "donut-caption" });
  caption.textContent = "Total Tasks";
  svg.append(totalText, caption);
  return svg;
}

function legend(byStatus, total) {
  return h("div", { class: "legend" }, STATUSES.map((status) => {
    const value = byStatus[status.key];
    const percent = total ? Math.round((value / total) * 100) : 0;
    return h("div", { class: "legend-row" },
      h("span", { class: "dot", style: `background:${status.color}` }),
      h("span", {}, status.label),
      h("span", { class: "legend-count" }, value),
      h("span", { class: "legend-pct" }, `${percent}%`),
    );
  }));
}

function priorityBars(open) {
  const max = Math.max(1, ...PRIORITIES.map((p) => open[p.key]));
  return PRIORITIES.map((p) => h("div", { class: "bar-row" },
    h("div", { class: "bar-head" }, h("span", {}, p.label), h("span", { class: "muted" }, open[p.key])),
    h("div", { class: "bar-track" },
      h("div", { class: "bar-fill", style: `width:${(open[p.key] / max) * 100}%;background:${p.color}` })),
  ));
}

function render(data) {
  const t = data.tasks;
  const cards = h("div", { class: "stat-grid" },
    statCard({ tone: "purple", iconName: "projects", label: "Total Projects", value: data.projects, sub: "In this organization" }),
    statCard({ tone: "blue", iconName: "tasks", label: "Total Tasks", value: t.total, sub: `${t.unassigned} unassigned` }),
    statCard({ tone: "green", iconName: "check", label: "Completed Tasks", value: t.by_status.done, sub: `${t.completion_rate}% completion rate`, subTone: "good" }),
    statCard({ tone: "orange", iconName: "clock", label: "Overdue Tasks", value: t.overdue, sub: `${t.due_soon} due in the next 7 days`, subTone: t.overdue > 0 ? "warn" : "" }),
  );
  const statusCard = h("div", { class: "card" },
    h("h2", { class: "panel-title" }, "Task Status"),
    h("div", { class: "donut-wrap" }, donutChart(t.by_status, t.total)),
    legend(t.by_status, t.total),
  );
  const priorityCard = h("div", { class: "card" },
    h("h2", { class: "panel-title" }, "Open Tasks by Priority"),
    priorityBars(data.open_by_priority),
  );
  return [cards, h("div", { class: "panel-row" }, statusCard, priorityCard)];
}

export function statsSection(org) {
  const root = h("div", {}, h("div", { class: "loading" }, "Loading dashboard..."));
  api.get(`/api/organizations/${org.id}/reports/dashboard/`)
    .then((data) => root.replaceChildren(...render(data)))
    .catch((err) => root.replaceChildren(
      h("div", { class: "card" }, h("p", { class: "form-error" }, `Could not load the dashboard: ${err.message}`)),
    ));
  return root;
}
