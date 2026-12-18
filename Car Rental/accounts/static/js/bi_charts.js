window.LuxuryBI = (function () {
  const GOLD = "#C89535";
  const GOLD_LIGHT = "#D2B376";
  const GOLD_DARK = "#936920";
  const TEXT = "#FAFBFB";
  const MUTED = "#BBBDBC";
  const GRID = "rgba(210, 179, 118, 0.12)";
  const PALETTE = [
    "#C89535",
    "#3B82F6",
    "#10B981",
    "#8B5CF6",
    "#F59E0B",
    "#EF4444",
    "#06B6D4",
  ];

  function baseOptions(extra) {
    return Object.assign(
      {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            labels: {
              color: MUTED,
              font: { family: "Inter, sans-serif", size: 12 },
            },
          },
          tooltip: {
            backgroundColor: "#06101A",
            titleColor: GOLD_LIGHT,
            bodyColor: TEXT,
            borderColor: GOLD_DARK,
            borderWidth: 1,
            padding: 10,
          },
        },
        scales: {
          x: {
            ticks: { color: MUTED, font: { size: 11 } },
            grid: { color: GRID },
          },
          y: {
            beginAtZero: true,
            ticks: { color: MUTED, font: { size: 11 } },
            grid: { color: GRID },
          },
        },
      },
      extra || {}
    );
  }

  function renderLine(canvasId, labels, data, label) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    new Chart(el, {
      type: "line",
      data: {
        labels: labels,
        datasets: [
          {
            label: label,
            data: data,
            borderColor: GOLD,
            backgroundColor: "rgba(200, 149, 53, 0.16)",
            borderWidth: 2.5,
            pointBackgroundColor: GOLD_LIGHT,
            pointRadius: 4,
            fill: true,
            tension: 0.32,
          },
        ],
      },
      options: baseOptions(),
    });
  }

  function renderBar(canvasId, labels, data, label, color) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    new Chart(el, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          {
            label: label,
            data: data,
            backgroundColor: color || "rgba(200, 149, 53, 0.78)",
            borderColor: GOLD_LIGHT,
            borderWidth: 1,
            borderRadius: 6,
          },
        ],
      },
      options: baseOptions(),
    });
  }

  function renderDoughnut(canvasId, labels, data) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    new Chart(el, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [
          {
            data: data,
            backgroundColor: PALETTE.slice(0, Math.max(labels.length, 1)),
            borderColor: "#0E1821",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              color: MUTED,
              padding: 14,
              font: { family: "Inter, sans-serif", size: 12 },
            },
          },
          tooltip: {
            backgroundColor: "#06101A",
            titleColor: GOLD_LIGHT,
            bodyColor: TEXT,
            borderColor: GOLD_DARK,
            borderWidth: 1,
          },
        },
      },
    });
  }

  return { renderLine, renderBar, renderDoughnut };
})();
