import { INICIO, categorias, criarConta, guardarAviso, login } from "./api.js";
import { erroDoEmail, ligarFormulario, marcarErro, sairSeLogado } from "./formulario.js";
import { erroDoTelefone, ligarMascaraTelefone, soDigitos } from "./telefone.js";

// Mesmos limites do back (SENHA_MIN e SENHA_MAX em db.py).
const SENHA_MIN = 8;
const SENHA_MAX = 128;

const form = document.getElementById("form-criar-conta");
const { nome, email, telefone, oficio, senha, confirmar } = form.elements;
const ehPrestador = () => form.elements.papel.value === "prestador";

ligarMascaraTelefone(telefone);

// ---------- ofício: só para prestador ----------

async function carregarOficios() {
  if (oficio.options.length > 1) return; // já carregados
  try {
    const lista = await categorias();
    if (oficio.options.length > 1) return; // outra chamada terminou antes
    for (const c of lista) oficio.add(new Option(c.oficio, c.id));
    marcarErro(oficio, "");
  } catch {
    if (ehPrestador()) marcarErro(oficio, ERRO_OFICIOS);
  }
}

const ERRO_OFICIOS = "Não foi possível carregar os ofícios. Toque em Criar conta para tentar de novo.";

function mostrarOficio() {
  for (const campo of form.querySelectorAll("[data-so-prestador]")) campo.hidden = !ehPrestador();
  if (ehPrestador()) {
    carregarOficios();
  } else {
    marcarErro(oficio, "");
  }
}

for (const opcao of form.elements.papel) opcao.addEventListener("change", mostrarOficio);

if (new URLSearchParams(location.search).get("papel") === "prestador") {
  form.elements.papel.value = "prestador";
}
mostrarOficio();

// ---------- validação e envio ----------

function erroDoOficio() {
  if (oficio.options.length > 1) return oficio.value ? "" : "Selecione seu ofício.";
  carregarOficios();
  return ERRO_OFICIOS;
}

function erroDaSenha(valor) {
  const tamanho = [...valor].length; // conta caracteres como o back
  if (!tamanho) return "Crie uma senha.";
  if (tamanho < SENHA_MIN || tamanho > SENHA_MAX) {
    return `A senha deve ter de ${SENHA_MIN} a ${SENHA_MAX} caracteres.`;
  }
  return "";
}

function erroDaConfirmacao() {
  if (!confirmar.value) return "Repita a senha.";
  return confirmar.value === senha.value ? "" : "As senhas não são iguais.";
}

ligarFormulario(form, {
  textoEnviando: "Criando conta…",
  validar() {
    marcarErro(nome, nome.value.trim() ? "" : "Informe seu nome.");
    if (ehPrestador()) marcarErro(oficio, erroDoOficio());
    marcarErro(email, erroDoEmail(email.value));
    marcarErro(telefone, erroDoTelefone(telefone.value));
    marcarErro(senha, erroDaSenha(senha.value));
    marcarErro(confirmar, erroDaConfirmacao());
  },
  async enviar() {
    const endereco = email.value.trim();
    try {
      await criarConta({
        nome: nome.value.trim(),
        email: endereco,
        senha: senha.value,
        papel: form.elements.papel.value,
        telefone: soDigitos(telefone.value),
        ...(ehPrestador() && { categoria_id: oficio.value }),
      });
    } catch (erro) {
      if (erro.status !== 409) throw erro;
      marcarErro(email, erro.message); // e-mail já cadastrado
      return false;
    }
    try {
      const { usuario } = await login(endereco, senha.value);
      location.replace(INICIO[usuario.papel]);
    } catch {
      // A conta existe; só o login automático falhou.
      guardarAviso("Conta criada. Entre com seu e-mail e senha.");
      location.replace("/");
    }
    return true;
  },
});

sairSeLogado();
