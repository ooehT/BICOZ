// H08 · Avaliações: lista de comentários (telas 02 e 06) e formulário com estrelas (tela 02).
import { avaliacoes as buscarAvaliacoes, avaliar } from "./api.js";
import { estrelas } from "./prestador.js";

const COMENTARIO_MAX = 300; // mesmo limite do back (COMENTARIO_MAX em db.py)
const NOMES_NOTA = ["Péssimo", "Ruim", "Regular", "Bom", "Excelente"];

// ---------- lista (usada também na tela 06) ----------

function criarItem(a) {
  const item = document.createElement("li");
  item.className = "avaliacao";

  const topo = document.createElement("p");
  topo.className = "avaliacao__topo";
  const nota = document.createElement("span");
  nota.className = "avaliacao__estrelas";
  nota.setAttribute("role", "img");
  nota.setAttribute("aria-label", `${a.nota} de 5 estrelas`);
  nota.textContent = estrelas(a.nota);
  const quem = document.createElement("span");
  quem.className = "avaliacao__autor";
  quem.textContent = `${a.autor} · ${new Date(a.criado_em).toLocaleDateString("pt-BR")}`;
  topo.append(nota, quem);
  item.append(topo);

  if (a.comentario) {
    const texto = document.createElement("p");
    texto.className = "avaliacao__comentario";
    texto.textContent = a.comentario;
    item.append(texto);
  }
  return item;
}

// lista: <ul>; vazia: <p> mostrado quando ainda não há avaliações.
export function desenharAvaliacoes(lista, vazia, avaliacoes) {
  lista.replaceChildren(...avaliacoes.map(criarItem));
  vazia.hidden = avaliacoes.length > 0;
}

// ---------- painel 02 ----------
// Os elementos só existem em servicos.html; nas outras páginas, só a lista é usada.

const $ = (id) => document.getElementById(id);
const secao = $("avaliacoes");
let souMorador = false;
let idAberto = null;
let pedidoAtual = 0;

function mostrar(elemento, texto) {
  elemento.textContent = texto ?? "";
  elemento.hidden = !texto;
}

// Só o morador avalia; o prestador que abre a lista vê as avaliações, sem o botão.
export function definirPapel(papel) {
  souMorador = papel === "morador";
}

function marcarEstrelas(valor) {
  for (const rotulo of secao.querySelectorAll(".estrelas__opcao")) {
    rotulo.classList.toggle("estrelas__opcao--acesa", Number(rotulo.dataset.nota) <= valor);
  }
  $("estrelas-nome").textContent = valor ? NOMES_NOTA[valor - 1] : "Toque nas estrelas";
}

function fecharFormulario() {
  const form = $("form-avaliacao");
  form.reset();
  form.hidden = true;
  marcarEstrelas(0);
  mostrar($("avaliacao-erro"), "");
  contar();
}

function contar() {
  const comentario = $("avaliacao-comentario");
  $("avaliacao-contador").textContent = `${comentario.value.length}/${COMENTARIO_MAX}`;
}

async function carregar(id, mensagem = "") {
  const pedido = ++pedidoAtual;
  try {
    const d = await buscarAvaliacoes(id);
    if (pedido !== pedidoAtual) return;
    desenharAvaliacoes($("avaliacoes-lista"), $("avaliacoes-vazia"), d.avaliacoes);
    $("avaliar-abrir").hidden = !d.pode_avaliar;
    let aviso = mensagem;
    if (!aviso && souMorador && !d.pode_avaliar) {
      aviso = "Você avaliou este prestador nas últimas 24 horas. Avalie de novo depois do próximo atendimento.";
    }
    mostrar($("avaliar-aviso"), aviso);
    mostrar($("avaliacoes-erro"), "");
  } catch (e) {
    if (pedido !== pedidoAtual) return;
    if (e.status === 401) {
      location.replace("/");
      return;
    }
    mostrar($("avaliacoes-erro"), e.message);
  }
}

// Chamado ao abrir o painel 02.
export function abrirAvaliacoes(id) {
  idAberto = id;
  fecharFormulario();
  $("avaliar-abrir").hidden = true;
  mostrar($("avaliar-aviso"), "");
  $("avaliacoes-lista").replaceChildren();
  $("avaliacoes-vazia").hidden = true;
  carregar(id);
}

// Chamado ao fechar o painel: descarta respostas que ainda estejam a caminho.
export function fecharAvaliacoes() {
  pedidoAtual++;
  fecharFormulario();
}

if (secao) {
  const form = $("form-avaliacao");
  const enviar = form.querySelector('[type="submit"]');

  $("avaliar-abrir").addEventListener("click", () => {
    form.hidden = false;
    $("avaliar-abrir").hidden = true;
    form.querySelector('input[name="nota"]').focus();
  });

  $("avaliar-cancelar").addEventListener("click", () => {
    fecharFormulario();
    $("avaliar-abrir").hidden = false;
  });

  form.addEventListener("change", (e) => {
    if (e.target.name === "nota") {
      marcarEstrelas(Number(e.target.value));
      mostrar($("avaliacao-erro"), "");
    }
  });
  $("avaliacao-comentario").addEventListener("input", contar);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (enviar.disabled) return;
    const nota = Number(form.elements.nota.value);
    if (!nota) {
      mostrar($("avaliacao-erro"), "Escolha de 1 a 5 estrelas.");
      form.querySelector('input[name="nota"]').focus();
      return;
    }
    const id = idAberto;
    enviar.disabled = true;
    enviar.textContent = "Enviando…";
    try {
      await avaliar(id, { nota, comentario: $("avaliacao-comentario").value });
      fecharFormulario();
      await carregar(id, "Obrigado pela avaliação!");
    } catch (erro) {
      if (erro.status === 401) {
        location.replace("/");
        return;
      }
      if (erro.status === 409) {
        // Já avaliou nas últimas 24 h (talvez em outra aba).
        fecharFormulario();
        await carregar(id, erro.message);
      } else {
        mostrar($("avaliacao-erro"), erro.message);
      }
    } finally {
      enviar.disabled = false;
      enviar.textContent = "Enviar avaliação";
    }
  });
}
