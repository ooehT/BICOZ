import { lerAviso } from "./api.js";
import { conferirSessao, ligarSair } from "./sessao.js";

const conta = document.getElementById("conta");
const aviso = document.getElementById("aviso");

function mostrarAviso(texto) {
  aviso.textContent = texto ?? "";
  aviso.hidden = !texto;
}

ligarSair(document.getElementById("sair"), mostrarAviso);

try {
  const usuario = await conferirSessao();
  if (usuario) {
    conta.textContent = `Você entrou como ${usuario.papel} (${usuario.email}).`;
    mostrarAviso(lerAviso());
  }
} catch (erro) {
  mostrarAviso(erro.message);
}
