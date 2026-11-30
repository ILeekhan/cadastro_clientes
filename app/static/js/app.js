/* CadClientes — interações da interface */
(function () {
  "use strict";

  // ---------- Tema claro/escuro ----------
  const raiz = document.documentElement;
  const botaoTema = document.getElementById("alternar-tema");
  function atualizarIconeTema() {
    if (!botaoTema) return;
    const escuro = raiz.getAttribute("data-bs-theme") === "dark";
    botaoTema.innerHTML = escuro ? '<i class="bi bi-sun"></i>' : '<i class="bi bi-moon-stars"></i>';
  }
  if (botaoTema) {
    botaoTema.addEventListener("click", function () {
      const novo = raiz.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
      raiz.setAttribute("data-bs-theme", novo);
      try { localStorage.setItem("tema", novo); } catch (e) { /* armazenamento indisponível */ }
      atualizarIconeTema();
    });
    atualizarIconeTema();
  }

  // ---------- Confirmação de ações destrutivas ----------
  const modalEl = document.getElementById("modal-confirmar");
  const modal = modalEl && window.bootstrap ? new bootstrap.Modal(modalEl) : null;
  let formPendente = null;
  document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
    form.addEventListener("submit", function (ev) {
      if (form.dataset.confirmado === "1") return;
      ev.preventDefault();
      formPendente = form;
      if (modal) {
        document.getElementById("modal-confirmar-texto").textContent = form.dataset.confirmar;
        modal.show();
      } else if (window.confirm(form.dataset.confirmar)) {
        form.dataset.confirmado = "1";
        form.submit();
      }
    });
  });
  const botaoOk = document.getElementById("modal-confirmar-ok");
  if (botaoOk) {
    botaoOk.addEventListener("click", function () {
      if (!formPendente) return;
      formPendente.dataset.confirmado = "1";
      formPendente.submit();
    });
  }

  // ---------- Máscaras de CPF e telefone ----------
  const mascaras = {
    cnpj: function (v) {
      v = v.replace(/\D/g, "").slice(0, 14);
      return v.replace(/^(\d{2})(\d)/, "$1.$2").replace(/^(\d{2})\.(\d{3})(\d)/, "$1.$2.$3")
        .replace(/\.(\d{3})(\d)/, ".$1/$2").replace(/(\d{4})(\d{1,2})$/, "$1-$2");
    },
    cpf: function (v) {
      v = v.replace(/\D/g, "").slice(0, 11);
      return v.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");
    },
    telefone: function (v) {
      v = v.replace(/\D/g, "").slice(0, 11);
      if (v.length > 10) return v.replace(/^(\d{2})(\d{5})(\d{0,4}).*/, "($1) $2-$3");
      if (v.length > 6) return v.replace(/^(\d{2})(\d{4})(\d{0,4}).*/, "($1) $2-$3");
      if (v.length > 2) return v.replace(/^(\d{2})(\d{0,5})/, "($1) $2");
      return v.length ? "(" + v : v;
    },
  };
  document.querySelectorAll("[data-mascara]").forEach(function (input) {
    const fn = mascaras[input.dataset.mascara];
    if (!fn) return;
    input.addEventListener("input", function () { input.value = fn(input.value); });
    if (input.value) input.value = fn(input.value);
  });

  // ---------- Mostrar/ocultar senha ----------
  document.querySelectorAll("[data-mostrar-senha]").forEach(function (botao) {
    botao.addEventListener("click", function () {
      const campo = document.getElementById(botao.dataset.mostrarSenha);
      const visivel = campo.type === "text";
      campo.type = visivel ? "password" : "text";
      botao.innerHTML = visivel ? '<i class="bi bi-eye"></i>' : '<i class="bi bi-eye-slash"></i>';
    });
  });

  // ---------- Indicador de força da senha ----------
  function calcularForca(s) {
    let pontos = 0;
    if (s.length >= 8) pontos++;
    if (s.length >= 12) pontos++;
    if (/[a-z]/.test(s) && /[A-Z]/.test(s)) pontos++;
    if (/\d/.test(s)) pontos++;
    if (/[^A-Za-z0-9]/.test(s)) pontos++;
    return pontos;
  }
  document.querySelectorAll("[data-forca-senha]").forEach(function (campo) {
    const container = campo.closest(".mb-3, [class*='col-']") || campo.parentElement;
    const barra = container.querySelector(".forca-senha .progress-bar");
    if (!barra) return;
    campo.addEventListener("input", function () {
      const p = calcularForca(campo.value);
      const cores = ["bg-danger", "bg-danger", "bg-warning", "bg-info", "bg-success", "bg-success"];
      barra.className = "progress-bar " + cores[p];
      barra.style.width = campo.value ? Math.max(15, p * 20) + "%" : "0";
    });
  });

  // ---------- Gerar senha forte ----------
  document.querySelectorAll("[data-gerar-senha]").forEach(function (botao) {
    botao.addEventListener("click", function () {
      const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%&*";
      const valores = new Uint32Array(14);
      crypto.getRandomValues(valores);
      let senha = Array.from(valores, function (n) { return chars[n % chars.length]; }).join("");
      senha = senha.slice(0, 12) + "a" + (valores[0] % 10);
      const campo = document.getElementById("senha");
      const confirmar = document.getElementById("confirmar_senha");
      campo.value = senha;
      if (confirmar) confirmar.value = senha;
      campo.type = "text";
      campo.dispatchEvent(new Event("input"));
    });
  });

  // ---------- Pessoa física x jurídica ----------
  const radiosTipo = document.querySelectorAll("[data-tipo-pessoa]");
  function atualizarTipoPessoa() {
    const marcado = document.querySelector("[data-tipo-pessoa]:checked");
    const pj = marcado && marcado.value === "PJ";
    document.querySelectorAll(".campos-pj").forEach(function (el) { el.classList.toggle("d-none", !pj); });
    document.querySelectorAll(".campos-pf").forEach(function (el) { el.classList.toggle("d-none", pj); });
  }
  radiosTipo.forEach(function (r) { r.addEventListener("change", atualizarTipoPessoa); });
  if (radiosTipo.length) atualizarTipoPessoa();

  // ---------- Copiar para a área de transferência ----------
  document.querySelectorAll("[data-copiar]").forEach(function (botao) {
    botao.addEventListener("click", function () {
      const alvo = document.getElementById(botao.dataset.copiar);
      const texto = alvo.value !== undefined && alvo.tagName === "INPUT" ? alvo.value
        : Array.from(alvo.querySelectorAll("code")).map(function (c) { return c.textContent; }).join("\n") || alvo.textContent;
      const original = botao.innerHTML;
      function ok() {
        botao.innerHTML = '<i class="bi bi-check2"></i> Copiado';
        setTimeout(function () { botao.innerHTML = original; }, 1500);
      }
      if (navigator.clipboard) {
        navigator.clipboard.writeText(texto.trim()).then(ok, function () { if (alvo.select) { alvo.select(); } });
      } else if (alvo.select) {
        alvo.select(); document.execCommand("copy"); ok();
      }
    });
  });

  // ---------- Fecha alertas de sucesso automaticamente ----------
  setTimeout(function () {
    document.querySelectorAll(".flash-area .alert-success, .flash-area .alert-info").forEach(function (el) {
      if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close();
    });
  }, 5000);
})();
