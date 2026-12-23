const chart = document.querySelector("#combat-chart");
const data = document.querySelector("#combat-data");
const slot = document.querySelector("#sim-slot");

if (slot) {
    slot.addEventListener("change", () => {
        const url = new URL(window.location.href);
        url.search = new URLSearchParams({slot: slot.value});
        window.location.assign(url);
    });
}

const boss = document.querySelector("#sim-boss");
boss?.addEventListener("change", () => {
    boss.form.requestSubmit(boss.form.querySelector('[name="refresh"]'));
});

// The browser cannot point at a wrong value inside a closed section, so open it first.
document.querySelector(".simulation-form")?.addEventListener("invalid", event => {
    event.target.closest("details")?.setAttribute("open", "");
}, true);

if (chart && data) {
    const series = JSON.parse(data.textContent).filter(row => row.outcome);
    const colors = ["#e3bc75", "#df7373", "#8acfc6", "#b2adef"];
    function draw() {
        const width = Math.max(160, chart.clientWidth);
        const columns = Math.max(1, Math.floor((width - 26) / 100));
        const extra = 20 * (Math.ceil(series.length / columns) - 1);
        const height = Math.max(190, Math.round(Math.min(380, width * 0.6))) + extra;
        const ratio = window.devicePixelRatio || 1;
        chart.width = width * ratio;
        chart.height = height * ratio;
        chart.style.height = height + "px";
        const ctx = chart.getContext("2d");
        ctx.scale(ratio, ratio);
        const left = 50, right = width - 16, top = 18, bottom = height - 55 - extra;
        const maximum = Math.max(...series.map(row => row.outcome.initial_health));
        const duration = series[0].outcome.health.length - 1;
        const x = time => left + time / duration * (right - left);
        const y = health => bottom - health / maximum * (bottom - top);
        ctx.font = "12px system-ui";
        ctx.strokeStyle = "#725638";
        ctx.fillStyle = "#e8d7bf";
        for (let i = 0; i <= 4; i++) {
            const health = maximum * i / 4;
            ctx.beginPath(); ctx.moveTo(left, y(health)); ctx.lineTo(right, y(health)); ctx.stroke();
            ctx.fillText(Math.round(health).toString(), 4, y(health) + 4);
            ctx.fillText(duration * i / 4 + "s", x(duration * i / 4) - 8, bottom + 17);
        }
        series.forEach((row, i) => {
            const points = row.outcome.health;
            ctx.beginPath();
            points.forEach((point, t) => t ? ctx.lineTo(x(t), y(point.maximum)) : ctx.moveTo(x(t), y(point.maximum)));
            for (let t = points.length - 1; t >= 0; t--) ctx.lineTo(x(t), y(points[t].minimum));
            ctx.closePath(); ctx.fillStyle = colors[i] + "30"; ctx.fill();
            ctx.beginPath();
            points.forEach((point, t) => t ? ctx.lineTo(x(t), y(point.median)) : ctx.moveTo(x(t), y(point.median)));
            ctx.setLineDash([[], [7, 3], [2, 3], [10, 3, 2, 3]][i]);
            ctx.strokeStyle = colors[i]; ctx.lineWidth = 2; ctx.stroke(); ctx.setLineDash([]);
            ctx.fillStyle = colors[i];
            ctx.fillText(row.kind, 12 + (i % columns) * 100, bottom + 43 + 20 * Math.floor(i / columns));
        });
    }
    new ResizeObserver(draw).observe(chart);
    draw();
}
