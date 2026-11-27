/* Painel de chamada: relógio, aviso sonoro e voz quando uma senha é chamada ou repetida. */
(function () {
  "use strict";

  var vivo = document.getElementById("painel-vivo");
  if (!vivo) return;
  var botao = document.getElementById("som");
  var relogio = document.getElementById("relogio");
  var ligacao = document.getElementById("ligacao");

  var somActivo = false;
  try { somActivo = localStorage.getItem("painel_som") === "1"; } catch (e) {}
  var audio = null;
  var anterior = null;

  function dois(n) { return (n < 10 ? "0" : "") + n; }

  function actualizarRelogio() {
    if (!relogio) return;
    var d = new Date();
    relogio.textContent = dois(d.getHours()) + ":" + dois(d.getMinutes());
  }

  function pintarBotao() {
    if (!botao) return;
    botao.textContent = somActivo ? "Som activo" : "Activar som";
    botao.setAttribute("aria-pressed", somActivo ? "true" : "false");
  }

  function bip() {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      audio = audio || new Ctx();
      if (audio.state === "suspended") audio.resume();
      var t0 = audio.currentTime;
      [660, 880].forEach(function (freq, i) {
        var osc = audio.createOscillator();
        var ganho = audio.createGain();
        osc.type = "sine";
        osc.frequency.value = freq;
        osc.connect(ganho);
        ganho.connect(audio.destination);
        var ini = t0 + i * 0.22;
        ganho.gain.setValueAtTime(0.0001, ini);
        ganho.gain.exponentialRampToValueAtTime(0.25, ini + 0.03);
        ganho.gain.exponentialRampToValueAtTime(0.0001, ini + 0.2);
        osc.start(ini);
        osc.stop(ini + 0.22);
      });
    } catch (e) {}
  }

  function falar(texto) {
    try {
      if (!("speechSynthesis" in window)) return;
      var fala = new SpeechSynthesisUtterance(texto);
      fala.lang = "pt-PT";
      fala.rate = 0.9;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(fala);
    } catch (e) {}
  }

  function anunciar(el) {
    if (!somActivo) return;
    bip();
    var texto = "Senha " + el.getAttribute("data-letra") + " " + el.getAttribute("data-numero") +
      ", balcão " + el.getAttribute("data-balcao");
    window.setTimeout(function () { falar(texto); }, 500);
  }

  function verificar() {
    var actual = {};
    var novos = [];
    vivo.querySelectorAll(".balcao[data-balcao]").forEach(function (el) {
      if (el.getAttribute("data-estado") !== "chamada") return;
      var b = el.getAttribute("data-balcao");
      var chave = el.getAttribute("data-senha") + ":" + el.getAttribute("data-chamadas");
      actual[b] = chave;
      if (anterior !== null && anterior[b] !== chave) novos.push(el);
    });
    anterior = actual;

    novos.forEach(function (el, i) {
      el.classList.add("chamando");
      window.setTimeout(function () { anunciar(el); }, i * 4000);
    });
    var destaque = vivo.querySelector(".destaque-card");
    if (destaque && novos.some(function (el) {
      return el.getAttribute("data-balcao") === destaque.getAttribute("data-balcao");
    })) {
      destaque.classList.add("chamando");
    }
  }

  if (botao) {
    botao.addEventListener("click", function () {
      somActivo = !somActivo;
      try { localStorage.setItem("painel_som", somActivo ? "1" : "0"); } catch (e) {}
      pintarBotao();
      if (somActivo) bip();
    });
  }

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.target === vivo) verificar();
  });
  document.body.addEventListener("htmx:afterRequest", function (e) {
    if (e.target !== vivo || !ligacao) return;
    ligacao.hidden = !!(e.detail && e.detail.successful);
  });

  actualizarRelogio();
  window.setInterval(actualizarRelogio, 1000);
  pintarBotao();
  verificar();
})();
