// Telas 03A e 03B · O prestador troca o próprio status com um toque (H01).
import { definirStatus, lerAviso, prestador as buscarPrestador } from "./api.js";
import { conferirSessao, ligarSair } from "./sessao.js";

// Também atualiza se o status mudar em outro aparelho ou aba.
const INTERVALO_MS = 1500;

const TEXTOS = {
  disponivel: {
    icone: "✅",
    titulo: "Você está DISPONÍVEL para chamados",
    frase: "Moradores podem ver e ligar para você agora.",
    acao: "Toque para ficar OCUPADO",
  },
  ocupado: {
    icone: "⛔",
    titulo: "Você está OCUPADO",
    frase: "Você aparece no fim da lista, sem destaque.",
    acao: "Toque para ficar DISPONÍVEL",
  },
};

const nome = document.getElementById("nome");
const aviso = document.getElementById("aviso");
const erro = document.getElementById("erro");
const botao = document.getElementById("status");
const anuncio = document.getElementById("anuncio");
const el = (id) => document.getElementById(`status-${id}`);

let prestadorId = null;
let statusAtual = null;
let salvando = false;
let pedidoAtual = 0; // descarta consultas que chegarem depois de uma troca
let temporizador = null;

function mostrar(elemento, texto) {
  elemento.textContent = texto ?? "";
  elemento.hidden = !texto;
}

function desenhar(p) {
  nome.textContent = p.nome;
  if (p.status === statusAtual) return;
  statusAtual = p.status;
  const t = TEXTOS[p.status];
  botao.classList.toggle("status--ocupado", p.status === "ocupado");
  el("icone").textContent = t.icone;
  el("titulo").textContent = t.titulo;
  el("frase").textContent = t.frase;
  el("acao").textContent = t.acao;
  botao.hidden = false;
}

function tratarErro(e) {
  if (e.status === 401) {
    location.replace("/");
    return true;
  }
  mostrar(erro, e.message);
  return false;
}

async function atualizar() {
  clearTimeout(temporizador);
  if (!salvando) {
    const pedido = ++pedidoAtual;
    try {
      const p = await buscarPrestador(prestadorId);
      if (pedido !== pedidoAtual) return;
      mostrar(erro, "");
      desenhar(p);
    } catch (e) {
      if (pedido !== pedidoAtual) return;
      if (tratarErro(e)) return;
    }
  }
  if (!document.hidden) temporizador = setTimeout(atualizar, INTERVALO_MS);
}

// Envia o status desejado (não um "alternar"): dois toques rápidos ou duas abas
// abertas não deixam o status ao contrário do que o prestador vê.
async function trocar() {
  if (salvando || !statusAtual) return;
  const desejado = statusAtual === "disponivel" ? "ocupado" : "disponivel";
  salvando = true;
  pedidoAtual++;
  botao.setAttribute("aria-busy", "true");
  el("acao").textContent = "Salvando…";
  try {
    const p = await definirStatus(prestadorId, desejado);
    mostrar(erro, "");
    statusAtual = null; // força redesenhar o texto do botão
    desenhar(p);
    anuncio.textContent = p.status === "disponivel" ? "Agora você está disponível." : "Agora você está ocupado.";
  } catch (e) {
    if (tratarErro(e)) return;
    el("acao").textContent = TEXTOS[statusAtual].acao;
  } finally {
    salvando = false;
    botao.removeAttribute("aria-busy");
  }
  atualizar();
}

botao.addEventListener("click", trocar);
ligarSair(document.getElementById("sair"), (texto) => mostrar(erro, texto));

async function iniciar() {
  let usuario;
  try {
    usuario = await conferirSessao();
  } catch (e) {
    mostrar(erro, e.message);
    temporizador = setTimeout(iniciar, INTERVALO_MS);
    return;
  }
  if (!usuario) return;
  nome.textContent = usuario.nome;
  mostrar(aviso, lerAviso());
  if (usuario.prestador_id == null) {
    mostrar(erro, "Sua conta ainda não tem perfil de prestador. Fale com a administração.");
    return;
  }
  prestadorId = usuario.prestador_id;
  atualizar();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) atualizar();
  });
}

iniciar();
