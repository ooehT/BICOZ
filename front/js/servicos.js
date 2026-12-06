import { categorias, lerAviso, prestadores } from "./api.js";
import { abrirContato } from "./contato.js";
import { definirPapel } from "./avaliacoes.js";
import { pintarAvatar, pintarBadge, textoNota } from "./prestador.js";
import { conferirSessao, ligarSair } from "./sessao.js";

const INTERVALO_MS = 1500; // status em tempo real; o RNF02 pede menos de 2 s

const chips = document.getElementById("chips");
const filtro = document.getElementById("apenas-disponiveis");
const aviso = document.getElementById("aviso");
const erro = document.getElementById("erro");
const vazia = document.getElementById("vazia");
const nota = document.getElementById("nota");

let listaCategorias = [];
let categoriaAtiva = null; // null = todas
let pedidoAtual = 0; // descarta respostas de filtros antigos
let temporizador = null;
let ultimaResposta = null; // só redesenha quando algo muda
let meuPrestadorId = null; // quando quem está vendo é um prestador

function mostrar(elemento, texto) {
  elemento.textContent = texto ?? "";
  elemento.hidden = !texto;
}

// ---------- chips ----------

// O chip tem 68 px: "Encanamento" vira "Encanam.", como no Figma.
const abreviar = (nome) => ([...nome].length > 8 ? [...nome].slice(0, 7).join("") + "." : nome);

function desenharChips() {
  chips.replaceChildren(...listaCategorias.map((c) => {
    const chip = document.getElementById("modelo-chip").content.firstElementChild.cloneNode(true);
    chip.querySelector(".chip__icone").textContent = c.icone ?? "";
    chip.querySelector(".chip__nome").textContent = abreviar(c.nome);
    chip.setAttribute("aria-label", c.nome);
    chip.setAttribute("aria-pressed", String(c.id === categoriaAtiva));
    chip.addEventListener("click", () => escolherCategoria(c.id));
    return chip;
  }));
}

// Tocar no chip ativo volta a mostrar todas as categorias.
function escolherCategoria(id) {
  categoriaAtiva = categoriaAtiva === id ? null : id;
  listaCategorias.forEach((c, i) => {
    chips.children[i].setAttribute("aria-pressed", String(c.id === categoriaAtiva));
  });
  mudarFiltro();
}

async function carregarCategorias() {
  const novas = await categorias();
  if (JSON.stringify(novas) === JSON.stringify(listaCategorias)) return;
  listaCategorias = novas;
  // A categoria selecionada pode ter sido desativada no banco.
  if (!novas.some((c) => c.id === categoriaAtiva)) categoriaAtiva = null;
  desenharChips();
}

// ---------- lista ----------

function criarCartao(p) {
  const item = document.getElementById("modelo-cartao").content.firstElementChild.cloneNode(true);
  const cartao = item.querySelector(".cartao");
  cartao.dataset.id = p.id;
  cartao.classList.toggle("cartao--ocupado", p.status === "ocupado");
  cartao.addEventListener("click", () => abrirContato(p)); // tela 02
  const nome = cartao.querySelector(".cartao__nome");
  nome.textContent = p.nome;
  if (p.id === meuPrestadorId) {
    const voce = document.createElement("span");
    voce.className = "cartao__voce";
    voce.textContent = " (você)";
    nome.append(voce);
  }
  cartao.querySelector(".cartao__oficio").textContent = p.oficio;
  cartao.querySelector(".cartao__nota").textContent = textoNota(p);
  pintarAvatar(cartao.querySelector(".avatar"), p);
  pintarBadge(cartao.querySelector(".badge"), p.status);
  return item;
}

// "2 eletricistas ocupados ocultos", "2 entregadores de gás ocupados ocultos".
// Só a primeira palavra vai para o plural. Ofícios que não são nome de profissão
// (ex.: "Frete") usam "prestadores".
function textoOcultos(quantos) {
  if (!quantos) return "";
  const oficio = listaCategorias.find((c) => c.id === categoriaAtiva)?.oficio.toLowerCase() ?? "";
  const [palavra, ...resto] = oficio.split(" ");
  const complemento = resto.length ? " " + resto.join(" ") : "";
  const um = quantos === 1;
  let quem = um ? "prestador" : "prestadores";
  if (/(ista|eiro|eira)$/.test(palavra)) quem = um ? oficio : palavra + "s" + complemento;
  else if (/or$/.test(palavra)) quem = um ? oficio : palavra + "es" + complemento;
  const estado = um ? "ocupado oculto" : "ocupados ocultos";
  return `${quantos} ${quem} ${estado} · desligue o filtro para ver todos`;
}

function desenharLista({ prestadores: lista, ocultados }) {
  for (const status of ["disponivel", "ocupado"]) {
    const doStatus = lista.filter((p) => p.status === status);
    document.getElementById(`lista-${status}`).replaceChildren(...doStatus.map(criarCartao));
    document.getElementById(`secao-${status}`).hidden = !doStatus.length;
  }
  let textoVazio = "";
  if (!lista.length) {
    if (ocultados) textoVazio = "Ninguém disponível agora.";
    else if (categoriaAtiva !== null) textoVazio = "Nenhum prestador nesta categoria ainda.";
    else textoVazio = "Nenhum prestador cadastrado ainda.";
  }
  mostrar(vazia, textoVazio);
  const texto = textoOcultos(ocultados);
  if (nota.textContent !== texto) nota.textContent = texto;
}

function limparLista() {
  desenharLista({ prestadores: [], ocultados: 0 });
  mostrar(vazia, "");
}

async function atualizar() {
  clearTimeout(temporizador);
  const pedido = ++pedidoAtual;
  try {
    if (!listaCategorias.length) await carregarCategorias();
    const resposta = await prestadores(categoriaAtiva, filtro.checked);
    if (pedido !== pedidoAtual) return;
    mostrar(erro, "");
    const texto = JSON.stringify(resposta);
    if (texto !== ultimaResposta) {
      ultimaResposta = texto;
      desenharLista(resposta);
    }
  } catch (e) {
    if (pedido !== pedidoAtual) return;
    if (e.status === 401) {
      location.replace("/");
      return;
    }
    if (ultimaResposta === null) limparLista(); // não deixa na tela a lista de outro filtro
    if (erro.textContent !== e.message) mostrar(erro, e.message);
  }
  if (!document.hidden) temporizador = setTimeout(atualizar, INTERVALO_MS);
}

function mudarFiltro() {
  ultimaResposta = null;
  atualizar();
}

// ---------- início ----------

filtro.addEventListener("change", mudarFiltro);
ligarSair(document.getElementById("sair"), (texto) => mostrar(erro, texto));

async function iniciar() {
  try {
    const usuario = await conferirSessao({ tambemPara: ["prestador"] });
    if (!usuario) return;
    definirPapel(usuario.papel);
    if (usuario.papel === "prestador") {
      meuPrestadorId = usuario.prestador_id;
      document.getElementById("voltar-status").hidden = false;
    }
  } catch (e) {
    mostrar(erro, e.message);
    temporizador = setTimeout(iniciar, INTERVALO_MS);
    return;
  }
  mostrar(aviso, lerAviso());
  atualizar();
  // Aba escondida não consulta o servidor; ao voltar, atualiza na hora.
  document.addEventListener("visibilitychange", async () => {
    if (document.hidden) return;
    await carregarCategorias().catch(() => {}); // as categorias podem ter mudado
    mudarFiltro();
  });
}

iniciar();
