// Controle de sessão das páginas internas.
import { INICIO, logout, usuarioAtual } from "./api.js";

// Devolve o usuário se a página é a do perfil dele; senão redireciona e devolve null.
// Falha de conexão segue como exceção para a página mostrar.
export async function conferirSessao() {
  try {
    const usuario = await usuarioAtual();
    if (location.pathname === INICIO[usuario.papel]) return usuario;
    location.replace(INICIO[usuario.papel]);
  } catch (erro) {
    if (erro.status !== 401) throw erro;
    location.replace("/");
  }
  return null;
}

export function ligarSair(botao, aoFalhar) {
  botao.addEventListener("click", async () => {
    try {
      await logout();
      location.replace("/");
    } catch (erro) {
      aoFalhar(erro.message);
    }
  });
}
