// Landing page: interactive projection demo (illustrative only, not financial advice)
(() => {
  const $ = id => document.getElementById(id);
  const money = n => "$" + Math.round(n).toLocaleString("en-US");
  const W = 480, H = 220, pad = 8, YEARS = 20;

  function project(save, ret, inf) {
    const m = ret / 100 / 12, nominal = [0], real = [0];
    let bal = 0;
    for (let mo = 1; mo <= YEARS * 12; mo++) {
      bal = bal * (1 + m) + save;
      if (mo % 12 === 0) {
        nominal.push(bal);
        real.push(bal / Math.pow(1 + inf / 100, mo / 12));
      }
    }
    return { nominal, real };
  }

  function path(series, max) {
    return series.map((v, i) => {
      const x = pad + (i / YEARS) * (W - pad * 2);
      const y = H - pad - (v / max) * (H - pad * 2);
      return (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
    }).join(" ");
  }

  function render() {
    const save = +$("in-save").value, ret = +$("in-ret").value, inf = +$("in-inf").value;
    $("o-save").textContent = money(save);
    $("o-ret").textContent = ret + "%";
    $("o-inf").textContent = inf + "%";
    const { nominal, real } = project(save, ret, inf);
    const max = Math.max(...nominal, 1);
    $("out-real").textContent = money(real[YEARS]);
    $("out-nom").textContent = money(nominal[YEARS]);
    $("chart").innerHTML =
      `<line x1="${pad}" y1="${H - pad}" x2="${W - pad}" y2="${H - pad}" stroke="#dbe2e8"/>` +
      `<path d="${path(nominal, max)}" fill="none" stroke="#9fb0bf" stroke-width="2" stroke-dasharray="5 4"/>` +
      `<path d="${path(real, max)}" fill="none" stroke="#0b7f86" stroke-width="3"/>` +
      `<text x="${pad}" y="16" font-size="12" fill="#5b6b7e">Dashed: before inflation. Solid: today's dollars.</text>`;
  }

  ["in-save", "in-ret", "in-inf"].forEach(id => $(id).addEventListener("input", render));
  render();
})();
