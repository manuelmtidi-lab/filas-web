/* Painel de chamada (TV): lê /painel/dados/ de poucos em poucos segundos, mostra a última chamada,
   os balcões e as chamadas recentes, e avisa com sinal e voz quando há uma chamada nova. */
(function () {
  "use strict";

  var raiz = document.getElementById("painel");
  if (!raiz) return;
  var url = raiz.getAttribute("data-url");

  var relogio = document.getElementById("relogio");
  var botao = document.getElementById("som");
  var ligacao = document.getElementById("ligacao");
  var blocoChamada = document.getElementById("d-chamada");
  var blocoVazio = document.getElementById("d-vazio");
  var destaque = document.getElementById("destaque");
  var rotulo = document.getElementById("d-rotulo");
  var codigo = document.getElementById("d-codigo");
  var balcao = document.getElementById("d-balcao");
  var servico = document.getElementById("d-servico");
  var prio = document.getElementById("d-prio");
  var listaBalcoes = document.getElementById("lista-balcoes");
  var listaRecentes = document.getElementById("lista-recentes");
  var emEspera = document.getElementById("em-espera");

  var somActivo = false;
  try { somActivo = localStorage.getItem("painel_som") === "1"; } catch (e) {}
  var audio = null;
  var chaveAnterior = null;

  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto !== undefined && texto !== null) el.textContent = texto;
    return el;
  }

  function limpar(no) {
    while (no.firstChild) no.removeChild(no.firstChild);
  }

  function pintarBotao() {
    if (!botao) return;
    botao.textContent = somActivo ? "Som activo" : "Activar som";
    botao.setAttribute("aria-pressed", somActivo ? "true" : "false");
  }

  /* ---- som e voz: funciona só depois de um toque no ecrã (regra dos browsers) ---- */
  var contexto = null;
  var libertado = false;
  var vozes = [];
  var vozPt = null;
  var guardadas = [];
  var temFala = ("speechSynthesis" in window) && ("SpeechSynthesisUtterance" in window);
  var estadoVoz = document.getElementById("estado-voz");

  function escolherVoz() {
    if (!temFala) return;
    vozes = window.speechSynthesis.getVoices() || [];
    vozPt = null;
    var preferidas = ["pt-pt", "pt-ao", "pt-br", "pt"];
    for (var i = 0; i < preferidas.length && !vozPt; i++) {
      for (var j = 0; j < vozes.length; j++) {
        var lingua = (vozes[j].lang || "").toLowerCase().replace("_", "-");
        if (lingua.indexOf(preferidas[i]) === 0) { vozPt = vozes[j]; break; }
      }
    }
    mostrarEstado();
  }

  function mostrarEstado() {
    if (!estadoVoz) return;
    var t = "";
    if (somActivo) {
      if (!libertado) t = "Toque no ecrã para activar o som";
      else if (!temFala) t = "Sem voz neste aparelho: só sinal sonoro";
      else if (vozes.length && !vozPt) t = "Sem voz em português: só sinal sonoro";
      else t = "Voz activa" + (vozPt ? ": " + vozPt.name : "");
    }
    estadoVoz.textContent = t;
    estadoVoz.hidden = !t;
  }

  function desbloquear() {
    if (libertado) return;
    libertado = true;
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) {
        contexto = contexto || new Ctx();
        if (contexto.state === "suspended") contexto.resume();
      }
    } catch (e) {}
    try {
      if (temFala) {
        var mudo = new SpeechSynthesisUtterance(" ");
        mudo.volume = 0;
        window.speechSynthesis.speak(mudo);
      }
    } catch (e) {}
    mostrarEstado();
  }

  function bip() {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      contexto = contexto || new Ctx();
      if (contexto.state === "suspended") contexto.resume();
      var t0 = contexto.currentTime;
      [660, 880].forEach(function (freq, i) {
        var osc = contexto.createOscillator();
        var ganho = contexto.createGain();
        osc.type = "sine";
        osc.frequency.value = freq;
        osc.connect(ganho);
        ganho.connect(contexto.destination);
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
    if (!temFala) return;
    if (vozes.length && !vozPt) return;
    try {
      var s = window.speechSynthesis;
      if (guardadas.length > 3) { s.cancel(); guardadas = []; }
      var fala = new SpeechSynthesisUtterance(texto);
      fala.lang = vozPt ? vozPt.lang : "pt-PT";
      if (vozPt) fala.voice = vozPt;
      fala.rate = 0.9;
      fala.volume = 1;
      guardadas.push(fala);
      fala.onend = fala.onerror = function () {
        var i = guardadas.indexOf(fala);
        if (i >= 0) guardadas.splice(i, 1);
      };
      window.setTimeout(function () {
        s.speak(fala);
        if (s.paused) s.resume();
      }, 150);
    } catch (e) {}
  }

  function anunciar(c) {
    if (!somActivo) return;
    if (!libertado) { mostrarEstado(); return; }
    bip();
    var texto = "Senha " + c.codigo.charAt(0) + " " + parseInt(c.codigo.slice(1), 10) + ", balcão " + c.balcao;
    window.setTimeout(function () { falar(texto); }, 500);
  }

  ["pointerdown", "touchend", "click", "keydown"].forEach(function (ev) {
    document.addEventListener(ev, desbloquear, true);
  });
  if (temFala) {
    escolherVoz();
    if (window.speechSynthesis.addEventListener) window.speechSynthesis.addEventListener("voiceschanged", escolherVoz);
    else window.speechSynthesis.onvoiceschanged = escolherVoz;
  }
  mostrarEstado();

  function piscar(el) {
    el.classList.remove("chamando");
    void el.offsetWidth;
    el.classList.add("chamando");
    window.setTimeout(function () { el.classList.remove("chamando"); }, 3200);
  }

  function pintar(d) {
    var c = d.chamada;
    var estado = "";
    if (c) {
      (d.balcoes || []).forEach(function (b) {
        if (b.numero === c.balcao && b.codigo === c.codigo) estado = b.estado;
      });
      rotulo.textContent = estado === "chamada" ? "A chamar agora" : (estado === "atendimento" ? "Em atendimento" : "Última chamada");
      codigo.textContent = c.codigo;
      balcao.textContent = "Balcão " + c.balcao;
      servico.textContent = c.servico || "";
      prio.hidden = !c.prioritaria;
      blocoChamada.hidden = false;
      blocoVazio.hidden = true;
    } else {
      blocoChamada.hidden = true;
      blocoVazio.hidden = false;
    }

    limpar(listaBalcoes);
    (d.balcoes || []).forEach(function (b) {
      var li = criar("li", "balcao flex items-center justify-between gap-3");
      li.setAttribute("data-estado", b.estado);
      li.appendChild(criar("span", "text-lg font-bold", "Balcão " + b.numero));
      li.appendChild(criar("span", "balcao-codigo text-3xl font-bold tabular-nums", b.codigo || "—"));
      listaBalcoes.appendChild(li);
    });

    limpar(listaRecentes);
    var recentes = d.recentes || [];
    if (!recentes.length) {
      listaRecentes.appendChild(criar("li", "py-2.5 text-muted", "Ainda sem chamadas."));
    }
    recentes.forEach(function (r) {
      var li = criar("li", "flex items-center justify-between gap-3 py-2.5");
      li.appendChild(criar("span", "text-2xl font-bold tabular-nums", r.codigo));
      li.appendChild(criar("span", "text-muted", "Balcão " + r.balcao));
      listaRecentes.appendChild(li);
    });

    emEspera.textContent = d.em_espera;
    if (relogio && d.hora) relogio.textContent = d.hora;

    if (c) {
      if (chaveAnterior !== null && c.chave !== chaveAnterior && estado === "chamada") {
        piscar(destaque);
        anunciar(c);
      }
      chaveAnterior = c.chave;
    } else if (chaveAnterior === null) {
      chaveAnterior = "";
    }
  }

  function buscar() {
    fetch(url, { cache: "no-store", credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error("http " + r.status);
        return r.json();
      })
      .then(function (d) {
        if (ligacao) ligacao.hidden = true;
        pintar(d);
      })
      .catch(function () {
        if (ligacao) ligacao.hidden = false;
      });
  }

  if (botao) {
    botao.addEventListener("click", function () {
      somActivo = !somActivo;
      try { localStorage.setItem("painel_som", somActivo ? "1" : "0"); } catch (e) {}
      pintarBotao();
      desbloquear();
      mostrarEstado();
      if (somActivo) {
        bip();
        window.setTimeout(function () { falar("Som activado"); }, 400);
      }
    });
  }

  function dois(n) { return (n < 10 ? "0" : "") + n; }
  window.setInterval(function () {
    if (!relogio) return;
    var d = new Date();
    relogio.textContent = dois(d.getHours()) + ":" + dois(d.getMinutes());
  }, 1000);

  pintarBotao();
  buscar();
  window.setInterval(buscar, 3000);
})();
