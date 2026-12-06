// Comunicação com o back. Todas as telas usam este módulo.

export class ErroApi extends Error {
  constructor(mensagem, status) {
    super(mensagem);
    this.status = status; // 0 = sem conexão com o servidor
  }
}

async function chamar(metodo, caminho, corpo) {
  const opcoes = { method: metodo, signal: AbortSignal.timeout(10_000) };
  if (corpo !== undefined) {
    opcoes.headers = { "Content-Type": "application/json" };
    opcoes.body = JSON.stringify(corpo);
  }
  let resposta;
  try {
    resposta = await fetch("/api" + caminho, opcoes);
  } catch {
    throw new ErroApi("Sem conexão com o servidor. Tente de novo.", 0);
  }
  const dados = await resposta.json().catch(() => null); // 204 não tem corpo
  if (!resposta.ok) {
    throw new ErroApi(dados?.erro ?? "Algo deu errado. Tente de novo.", resposta.status);
  }
  return dados;
}

export const login = (email, senha, papel) => chamar("POST", "/login", { email, senha, papel });
// dados: nome, email, senha, papel, telefone e, para prestador, categoria_id.
export const criarConta = (dados) => chamar("POST", "/usuarios", dados);
export const categorias = () => chamar("GET", "/categorias");
export const prestadores = (categoriaId, apenasDisponiveis) => {
  const filtros = new URLSearchParams({ apenas_disponiveis: apenasDisponiveis });
  if (categoriaId !== null) filtros.set("categoria_id", categoriaId);
  return chamar("GET", `/prestadores?${filtros}`);
};
export const prestador = (id) => chamar("GET", `/prestadores/${id}`);
export const definirStatus = (id, status) => chamar("PATCH", `/prestadores/${id}/status`, { status });
// dados: nome, telefone, categoria_id e descricao (telas 04/04B).
export const atualizarPerfil = (id, dados) => chamar("PUT", `/prestadores/${id}`, dados);
// H08 · avaliações. dados: nota (1 a 5) e comentario (opcional).
export const avaliacoes = (id) => chamar("GET", `/prestadores/${id}/avaliacoes`);
export const avaliar = (id, dados) => chamar("POST", `/prestadores/${id}/avaliacoes`, dados);
export const logout = () => chamar("POST", "/logout");
export const usuarioAtual = () => chamar("GET", "/me");

// Tela inicial de cada perfil.
export const INICIO = { morador: "/servicos", prestador: "/prestador" };

// Aviso levado de uma tela para a próxima (ex.: perfil diferente do selecionado no login).
// O navegador pode bloquear o sessionStorage; nesse caso o aviso apenas não aparece.
export function guardarAviso(texto) {
  try {
    if (texto) sessionStorage.setItem("aviso", texto);
    else sessionStorage.removeItem("aviso");
  } catch {}
}

export function lerAviso() {
  try {
    const texto = sessionStorage.getItem("aviso");
    sessionStorage.removeItem("aviso");
    return texto;
  } catch {
    return null;
  }
}
