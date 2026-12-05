// Comportamento comum dos formulários de acesso (login, criar conta, esqueci minha senha).
import { INICIO, usuarioAtual } from "./api.js";

// Mesma regra do back (EMAIL_RE em db.py).
const EMAIL = /^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$/i;

const mensagem = document.getElementById("mensagem");

export function mostrarMensagem(texto, erro = false) {
  mensagem.textContent = texto ?? "";
  mensagem.classList.toggle("mensagem--erro", erro);
  mensagem.hidden = !texto;
}

// Texto vazio limpa o erro.
export function marcarErro(input, texto) {
  const erro = document.getElementById(`${input.id}-erro`);
  erro.textContent = texto;
  erro.hidden = !texto;
  input.setAttribute("aria-invalid", String(Boolean(texto)));
  input.closest(".campo").classList.toggle("campo--invalido", Boolean(texto));
}

// Leva o foco ao primeiro campo com erro; devolve true se não houver nenhum.
export function semErros(form) {
  const invalido = form.querySelector('[aria-invalid="true"]');
  invalido?.focus();
  return !invalido;
}

export function erroDoEmail(valor) {
  if (!valor.trim()) return "Informe seu e-mail.";
  return EMAIL.test(valor.trim()) ? "" : "E-mail inválido.";
}

// Liga o formulário: valida, trava o botão durante o envio e mostra o erro do servidor.
// "enviar" devolve true quando a página vai mudar (o botão continua travado).
export function ligarFormulario(form, { validar, enviar, textoEnviando }) {
  const botao = form.querySelector('[type="submit"]');
  const textoNormal = botao.textContent;

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (botao.disabled) return;
    mostrarMensagem("");
    validar();
    if (!semErros(form)) return;
    botao.disabled = true;
    botao.textContent = textoEnviando;
    let saindo = false;
    try {
      saindo = await enviar();
    } catch (erro) {
      mostrarMensagem(erro.message, true);
    }
    if (saindo) return;
    botao.disabled = false;
    botao.textContent = textoNormal;
    semErros(form);
  });

  for (const input of form.querySelectorAll(".campo input, .campo select")) {
    input.addEventListener("input", () => marcarErro(input, ""));
  }

  for (const olho of form.querySelectorAll(".ver-senha")) {
    const senha = document.getElementById(olho.getAttribute("aria-controls"));
    olho.addEventListener("click", () => {
      const visivel = senha.type === "password";
      senha.type = visivel ? "text" : "password";
      olho.setAttribute("aria-pressed", String(visivel));
    });
  }
}

// Quem já está logado vai direto para a sua tela inicial.
export function sairSeLogado() {
  usuarioAtual().then(
    (usuario) => location.replace(INICIO[usuario.papel]),
    () => {},
  );
}
