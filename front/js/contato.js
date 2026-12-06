// Tela 02 · Detalhes e contato do prestador (H05). Painel que sobe sobre a lista.
import { prestador as buscarPrestador } from "./api.js";
import { abrirAvaliacoes, fecharAvaliacoes } from "./avaliacoes.js";
import { pintarAvatar, pintarBadge, textoNota } from "./prestador.js";
import { formatarTelefone } from "./telefone.js";

const INTERVALO_MS = 1500; // mesmo ritmo da lista: o status muda em tempo real
const MENSAGEM_WHATSAPP = "Olá! Vi seu contato no BICOZ e preciso de um serviço.";

const folha = document.getElementById("contato");
const el = (id) => document.getElementById(`contato-${id}`);
const avatar = el("avatar");
const nome = el("nome");
const oficio = el("oficio");
const nota = el("nota");
const badge = el("badge");
const erro = el("erro");
const ocupado = el("ocupado");
const telefone = el("telefone");
const descricao = el("descricao");
const whatsapp = el("whatsapp");
const ligar = el("ligar");

let idAberto = null;
let pedidoAtual = 0;
let temporizador = null;
let ultimaResposta = null;

function mostrar(elemento, texto) {
  elemento.textContent = texto ?? "";
  elemento.hidden = !texto;
}

// Sem href o link não é clicável nem focável: usado enquanto o telefone não chegou.
function ligarLinks(digitos) {
  if (digitos) {
    whatsapp.href = `https://wa.me/55${digitos}?text=${encodeURIComponent(MENSAGEM_WHATSAPP)}`;
    ligar.href = `tel:+55${digitos}`;
  } else {
    whatsapp.removeAttribute("href");
    ligar.removeAttribute("href");
  }
}

// Desenha o que se sabe do prestador. Os dados da lista não têm telefone nem descrição.
function desenhar(p) {
  avatar.style.backgroundColor = "";
  pintarAvatar(avatar, p);
  pintarBadge(badge, p.status);
  folha.classList.toggle("folha--ocupado", p.status === "ocupado");
  ocupado.hidden = p.status !== "ocupado";
  nome.textContent = p.nome;
  oficio.textContent = p.oficio;
  nota.textContent = textoNota(p);
  if ("telefone" in p) {
    telefone.textContent = formatarTelefone(p.telefone);
    mostrar(descricao, p.descricao?.trim());
    ligarLinks(p.telefone);
  }
}

async function atualizar() {
  clearTimeout(temporizador);
  const pedido = ++pedidoAtual;
  const id = idAberto;
  try {
    const p = await buscarPrestador(id);
    if (pedido !== pedidoAtual) return;
    mostrar(erro, "");
    const texto = JSON.stringify(p);
    if (texto !== ultimaResposta) {
      ultimaResposta = texto;
      desenhar(p);
    }
  } catch (e) {
    if (pedido !== pedidoAtual) return;
    if (e.status === 401) {
      location.replace("/");
      return;
    }
    if (e.status === 404) {
      // O prestador saiu da plataforma enquanto o painel estava aberto.
      mostrar(erro, "Este prestador não está mais disponível na plataforma.");
      ligarLinks(null);
      return;
    }
    if (erro.textContent !== e.message) mostrar(erro, e.message);
  }
  if (folha.open && !document.hidden) temporizador = setTimeout(atualizar, INTERVALO_MS);
}

// p: o prestador como veio da lista, para o painel abrir já preenchido.
export function abrirContato(p) {
  idAberto = p.id;
  ultimaResposta = null;
  mostrar(erro, "");
  telefone.textContent = "Carregando…";
  mostrar(descricao, "");
  ligarLinks(null);
  desenhar(p);
  folha.showModal();
  atualizar();
  abrirAvaliacoes(p.id);
}

folha.addEventListener("close", () => {
  clearTimeout(temporizador);
  fecharAvaliacoes();
  pedidoAtual++; // descarta a resposta que ainda estiver a caminho
  // A lista pode ter sido redesenhada com o painel aberto: devolve o foco ao cartão novo.
  if (!document.activeElement || document.activeElement === document.body) {
    document.querySelector(`.cartao[data-id="${idAberto}"]`)?.focus();
  }
});

// Tocar no fundo escurecido fecha. O conteúdo fica num div interno, então só o fundo
// tem o próprio <dialog> como alvo.
folha.addEventListener("click", (e) => {
  if (e.target === folha) folha.close();
});

el("fechar").addEventListener("click", () => folha.close());

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && folha.open) atualizar();
});
