/* Fundo do painel e do terminal: bilhetes a andar em fila até ao balcão. Ver DESIGN.md. */
(function () {
  "use strict";

  var canvas = document.getElementById("fundo-fila");
  if (!canvas || !canvas.getContext) return;
  var ctx = canvas.getContext("2d");
  if (!ctx) return;

  var reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var raiz = document.documentElement;

  var GAP = 24;            // distância mínima entre bilhetes (px)
  var MAX_POR_FAIXA = 14;
  var dpr = 1, W = 0, H = 0;
  var faixas = [];
  var ink = "245,245,232", marca = "253,245,27", vermelho = "246,2,1";
  var claro = false;
  var ultimo = 0, quadro = 0;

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

  function novo(x) {
    return { x: x, v: 18 + Math.random() * 30, prio: Math.random() < 0.18, st: -1, dur: 0, fade: 1 };
  }

  function montar() {
    dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    var n = W < 700 ? 4 : 6;
    var cx = W * (W < 700 ? 0.9 : 0.94);
    faixas = [];
    for (var i = 0; i < n; i++) {
      var f = { y: H * (0.12 + 0.76 * i / (n - 1)), cx: cx, fila: [] };
      var x = cx - 14 - Math.random() * 30;
      var k = 3 + Math.floor(Math.random() * 5);
      for (var j = 0; j < k && x > 10; j++) {
        f.fila.push(novo(x));
        x -= GAP + Math.random() * 70;
      }
      faixas.push(f);
    }
  }

  function passo(dt) {
    for (var i = 0; i < faixas.length; i++) {
      var f = faixas[i], fila = f.fila, j;
      for (j = 0; j < fila.length; j++) {
        var limite = j === 0 ? f.cx - 14 : fila[j - 1].x - GAP;
        fila[j].x = Math.min(fila[j].x + fila[j].v * dt, limite);
      }
      var lider = fila[0];
      if (lider && lider.x >= f.cx - 14.5) {
        if (lider.st < 0) { lider.st = 0; lider.dur = 2.5 + Math.random() * 3; }
        lider.st += dt;
        if (lider.st > lider.dur) {
          lider.fade -= dt * 2.5;
          if (lider.fade <= 0) fila.shift();
        }
      }
      var ultimoBilhete = fila[fila.length - 1];
      if (fila.length < MAX_POR_FAIXA && (!ultimoBilhete || ultimoBilhete.x > 40 + Math.random() * 60) &&
          Math.random() < dt * 0.7) {
        fila.push(novo(-18));
      }
    }
  }

  function desenhar() {
    ctx.clearRect(0, 0, W, H);
    var a = claro ? 0.26 : 0.3;
    for (var i = 0; i < faixas.length; i++) {
      var f = faixas[i];

      // Caminho da fila
      ctx.setLineDash([2, 7]);
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(" + ink + "," + (claro ? 0.10 : 0.08) + ")";
      ctx.beginPath();
      ctx.moveTo(0, f.y);
      ctx.lineTo(f.cx - 10, f.y);
      ctx.stroke();
      ctx.setLineDash([]);

      // Balcão
      ctx.fillStyle = "rgba(" + marca + "," + (claro ? 0.95 : 0.55) + ")";
      ctx.fillRect(f.cx - 6, f.y - 12, 3, 24);
      ctx.fillStyle = "rgba(" + vermelho + "," + (claro ? 0.55 : 0.4) + ")";
      ctx.fillRect(f.cx - 6, f.y + 12, 3, 4);

      // Bilhetes
      for (var j = 0; j < f.fila.length; j++) {
        var b = f.fila[j];
        var al = b.fade;
        if (b.prio) {
          ctx.fillStyle = "rgba(" + marca + "," + ((claro ? 0.9 : 0.5) * al).toFixed(3) + ")";
          ctx.fillRect(b.x - 8, f.y - 4.5, 16, 9);
        }
        ctx.strokeStyle = "rgba(" + ink + "," + ((b.prio ? a + 0.1 : a) * al).toFixed(3) + ")";
        ctx.strokeRect(b.x - 8, f.y - 4.5, 16, 9);
        ctx.beginPath();
        ctx.moveTo(b.x - 3, f.y);
        ctx.lineTo(b.x + 3, f.y);
        ctx.stroke();
      }

      // Pulso quando o balcão chama
      var lider = f.fila[0];
      if (lider && lider.st >= 0 && lider.st < 1 && !reduzir) {
        ctx.strokeStyle = "rgba(" + marca + "," + ((1 - lider.st) * (claro ? 0.9 : 0.55)).toFixed(3) + ")";
        ctx.beginPath();
        ctx.arc(f.cx - 4, f.y, 6 + lider.st * 24, 0, 6.2832);
        ctx.stroke();
      }
    }
  }

  function ciclo(agora) {
    quadro = window.requestAnimationFrame(ciclo);
    var dt = (agora - ultimo) / 1000;
    if (dt < 0.032) return;
    if (dt > 0.1) dt = 0.032;
    ultimo = agora;
    passo(dt);
    desenhar();
  }

  function simular(segundos) {
    for (var s = 0; s < segundos * 20; s++) passo(0.05);
  }

  cores();
  montar();
  simular(6);
  desenhar();

  if (!reduzir) {
    quadro = window.requestAnimationFrame(function (agora) { ultimo = agora; ciclo(agora); });
    document.addEventListener("visibilitychange", function () {
      window.cancelAnimationFrame(quadro);
      if (!document.hidden) quadro = window.requestAnimationFrame(function (agora) { ultimo = agora; ciclo(agora); });
    });
  }

  window.addEventListener("resize", function () {
    montar();
    simular(6);
    desenhar();
  });

  new MutationObserver(function () {
    cores();
    if (reduzir) desenhar();
  }).observe(raiz, { attributes: true, attributeFilter: ["class"] });
})();
