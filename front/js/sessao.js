// Controle de sessão das páginas internas.
import { INICIO, logout, usuarioAtual } from "./api.js";

// Devolve o usuário se a página é a do perfil dele (a inicial ou uma subpágina, como
// /prestador/perfil) ou se a página libera o perfil dele em "tambemPara";
// senão redireciona e devolve null.
// Falha de conexão segue como exceção para a página mostrar.
export async function conferirSessao({ tambemPara = [] } = {}) {
  try {
    const usuario = await usuarioAtual();
    const inicio = INICIO[usuario.papel];
    if (location.pathname === inicio || location.pathname.startsWith(inicio + "/")) return usuario;
    if (tambemPara.includes(usuario.papel)) return usuario;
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
