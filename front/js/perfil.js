// Tela 06 · O prestador vê o próprio perfil como os moradores o veem (H02).
import { lerAviso, prestador as buscarPrestador } from "./api.js";
import { pintarAvatar, pintarBadge } from "./prestador.js";
import { conferirSessao } from "./sessao.js";
import { formatarTelefone } from "./telefone.js";

const tela = document.querySelector(".perfil");
const erro = document.getElementById("erro");
const $ = (id) => document.getElementById(id);

function mostrarErro(texto) {
  erro.textContent = texto ?? "";
  erro.hidden = !texto;
}

function desenhar(p) {
  tela.classList.toggle("perfil--ocupado", p.status === "ocupado");
  pintarAvatar($("avatar"), p);
  pintarBadge($("badge"), p.status);
  $("nome").textContent = p.nome;
  $("oficio-topo").textContent = p.oficio;
  $("oficio").textContent = p.oficio;
  $("telefone").textContent = formatarTelefone(p.telefone);
  const descricao = p.descricao?.trim();
  $("descricao").textContent = descricao || "Você ainda não escreveu uma descrição.";
  $("descricao").classList.toggle("perfil__descricao--vazia", !descricao);
  $("cabecalho").hidden = false;
  $("dados").hidden = false;
}

async function carregar() {
  try {
    const usuario = await conferirSessao();
    if (!usuario) return;
    if (usuario.prestador_id == null) {
      mostrarErro("Sua conta ainda não tem perfil de prestador. Fale com a administração.");
      return;
    }
    desenhar(await buscarPrestador(usuario.prestador_id));
    mostrarErro("");
  } catch (e) {
    if (e.status === 401) {
      location.replace("/");
      return;
    }
    mostrarErro(e.message);
  }
}

// "Perfil atualizado." quando vem da tela 04.
const aviso = document.getElementById("aviso");
aviso.textContent = lerAviso() ?? "";
aviso.hidden = !aviso.textContent;

carregar();
// Ao voltar para a aba, mostra os dados mais recentes (ex.: status trocado em outra aba).
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) carregar();
});
