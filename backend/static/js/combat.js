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

if (chart && data) {
    const series = JSON.parse(data.textContent).filter(row => row.outcome);
    const colors = ["#e3bc75", "#df7373"];
    function draw() {
        const width = Math.max(260, chart.clientWidth);
        const height = Math.round(Math.min(380, width * 0.6));
        const ratio = window.devicePixelRatio || 1;
        chart.width = width * ratio;
        chart.height = height * ratio;
        chart.style.height = height + "px";
        const ctx = chart.getContext("2d");
        ctx.scale(ratio, ratio);
        const left = 50, right = width - 16, top = 18, bottom = height - 55;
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
            ctx.fillText(Math.round(duration * i / 4) + "s", x(duration * i / 4) - 8, bottom + 17);
        }
        series.forEach((row, i) => {
            const points = row.outcome.health;
            ctx.beginPath();
            points.forEach((point, t) => t ? ctx.lineTo(x(t), y(point.maximum)) : ctx.moveTo(x(t), y(point.maximum)));
            for (let t = points.length - 1; t >= 0; t--) ctx.lineTo(x(t), y(points[t].minimum));
            ctx.closePath(); ctx.fillStyle = colors[i] + "30"; ctx.fill();
            ctx.beginPath();
            points.forEach((point, t) => t ? ctx.lineTo(x(t), y(point.median)) : ctx.moveTo(x(t), y(point.median)));
            ctx.strokeStyle = colors[i]; ctx.lineWidth = 2; ctx.stroke();
            ctx.fillStyle = colors[i];
            ctx.fillText(row.kind, left + i * 100, height - 12);
        });
    }
    new ResizeObserver(draw).observe(chart);
    draw();
}
