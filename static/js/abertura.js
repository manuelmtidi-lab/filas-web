/* Aviso discreto no canto: marca ao abrir a sessão e saudação depois do login. Ver DESIGN.md. */
(function () {
  "use strict";

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (document.querySelector(".login-cartao")) return;

  var modo;
  try {
    if (sessionStorage.getItem("boasvindas")) {
      sessionStorage.removeItem("boasvindas");
      sessionStorage.setItem("abertura", "1");
      modo = "bv";
    } else if (!sessionStorage.getItem("abertura")) {
      sessionStorage.setItem("abertura", "1");
      modo = "abertura";
    } else {
      return;
    }
  } catch (e) { return; }

  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto) el.textContent = texto;
    return el;
  }

  var titulo, linha;
  if (modo === "bv") {
    var h = new Date().getHours();
    var saudacao = h < 12 ? "Bom dia" : (h < 19 ? "Boa tarde" : "Boa noite");
    var bruto = (document.body.getAttribute("data-nome") || "").trim().split(/[\s@]/)[0];
    var nome = bruto ? bruto.charAt(0).toUpperCase() + bruto.slice(1) : "";
    titulo = nome ? saudacao + ", " + nome : saudacao;
    linha = "O atendimento de hoje está pronto.";
  } else {
    titulo = "Filas";
    linha = "Gestão de filas e atendimento";
  }

  var aviso = criar("div", "aviso-abertura");
  aviso.setAttribute("role", "status");
  var modelo = document.querySelector(".logo-marca");
  if (modelo) {
    var logo = modelo.cloneNode(true);
    logo.setAttribute("width", "30");
    logo.setAttribute("height", "30");
    aviso.appendChild(logo);
  }
  var texto = criar("div", "aviso-texto");
  texto.appendChild(criar("strong", "", titulo));
  texto.appendChild(criar("small", "", linha));
  aviso.appendChild(texto);
  aviso.appendChild(criar("i", "aviso-tempo"));

  function fim() {
    if (aviso.parentNode) aviso.parentNode.removeChild(aviso);
  }
  aviso.addEventListener("click", fim);
  aviso.addEventListener("animationend", function (e) {
    if (e.animationName === "aviso-sai") fim();
  });
  document.body.appendChild(aviso);
  setTimeout(fim, 3500);
})();
