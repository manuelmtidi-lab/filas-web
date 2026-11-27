/* Fundo do login: rosácea de guilhoché, o padrão de segurança dos documentos de identificação. Ver DESIGN.md. */
(function () {
  "use strict";

  var canvas = document.getElementById("fundo");
  if (!canvas || !canvas.getContext) return;
  var ctx = canvas.getContext("2d");
  if (!ctx) return;

  var reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var raiz = document.documentElement;

  var ANEIS = 30;
  var PONTOS = 220;
  var LOBULOS = 14;

  var dpr = 1, W = 0, H = 0;
  var ink = "17,17,8", marca = "253,245,27", vermelho = "246,2,1";
  var claro = false;
  var rato = { x: 0, y: 0, ax: 0, ay: 0 };
  var t = 4, onda = 0, ultimo = 0, quadro = 0;

  function rgb(valor, padrao) {
    var m = /^#([0-9a-f]{6})$/i.exec((valor || "").trim());
    if (!m) return padrao;
    var n = parseInt(m[1], 16);
    return ((n >> 16) & 255) + "," + ((n >> 8) & 255) + "," + (n & 255);
  }

  function cores() {
    var cs = getComputedStyle(raiz);
    ink = rgb(cs.getPropertyValue("--c-ink"), ink);
    marca = rgb(cs.getPropertyValue("--c-marca"), marca);
    vermelho = rgb(cs.getPropertyValue("--c-marca-2"), vermelho);
    claro = !raiz.classList.contains("dark");
  }

  function medir() {
    dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    canvas.style.width = W + "px";
    canvas.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function desenhar() {
    ctx.clearRect(0, 0, W, H);
    var cx = W / 2 + rato.ax * 22;
    var cy = H / 2 + rato.ay * 14;
    var R = Math.min(W, H) * (W < 700 ? 0.92 : 0.8);
    var giro = t * 0.03;
    var p, k, q, base, amp, fase, a, th, r, x, y, cor;

    ctx.lineWidth = 1;
    for (k = 0; k < ANEIS; k++) {
      q = k / (ANEIS - 1);
      base = R * (0.16 + 0.84 * q);
      amp = base * (0.035 + 0.055 * q) * (1 + onda * 1.4);
      fase = k * 0.31 + t * 0.28;
      a = 0.07 + 0.2 * Math.max(0, 1 - Math.abs(q - 0.55) * 1.5);
      a *= claro ? 0.8 : 1.25;
      cor = k % 10 === 0 ? vermelho : (claro ? ink : marca);
      if (k % 10 === 0) a = claro ? 0.22 : 0.3;
      ctx.strokeStyle = "rgba(" + cor + "," + a.toFixed(3) + ")";
      ctx.beginPath();
      for (p = 0; p <= PONTOS; p++) {
        th = (p / PONTOS) * 6.2832 + giro;
        r = base + amp * Math.sin(LOBULOS * th + fase) + amp * 0.45 * Math.sin((LOBULOS + 3) * th - fase * 0.7);
        x = cx + r * Math.cos(th);
        y = cy + r * Math.sin(th);
        if (p === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  }

  function ciclo(agora) {
    quadro = window.requestAnimationFrame(ciclo);
    var dt = (agora - ultimo) / 1000;
    if (dt < 0.03) return;
    if (dt > 0.1) dt = 0.03;
    ultimo = agora;
    t += dt;
    onda *= Math.exp(-dt * 1.6);
    var k = 1 - Math.exp(-dt * 4);
    rato.ax += (rato.x - rato.ax) * k;
    rato.ay += (rato.y - rato.ay) * k;
    desenhar();
  }

  function arrancar() {
    quadro = window.requestAnimationFrame(function (agora) { ultimo = agora; ciclo(agora); });
  }

  cores();
  medir();
  desenhar();

  window.addEventListener("resize", function () {
    medir();
    desenhar();
  });

  new MutationObserver(function () {
    cores();
    if (reduzir) desenhar();
  }).observe(raiz, { attributes: true, attributeFilter: ["class"] });

  if (!reduzir) {
    window.addEventListener("pointermove", function (e) {
      rato.x = (e.clientX / W) * 2 - 1;
      rato.y = (e.clientY / H) * 2 - 1;
    }, { passive: true });
    window.addEventListener("pointerdown", function () { onda = 1; }, { passive: true });
    document.addEventListener("visibilitychange", function () {
      window.cancelAnimationFrame(quadro);
      if (!document.hidden) arrancar();
    });
    arrancar();
  }
})();
