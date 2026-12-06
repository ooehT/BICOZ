// Telas 04 e 04B · O prestador edita nome, telefone, ofício e descrição (H02).
// O status não muda aqui: ele é trocado na tela 03.
import { atualizarPerfil, categorias, guardarAviso, prestador as buscarPrestador } from "./api.js";
import { ligarFormulario, marcarErro, mostrarMensagem } from "./formulario.js";
import { conferirSessao } from "./sessao.js";
import { erroDoTelefone, formatarTelefone, ligarMascaraTelefone, soDigitos } from "./telefone.js";

const form = document.getElementById("form-perfil");
const campos = document.getElementById("campos");
const botao = form.querySelector('[type="submit"]');
const contador = document.getElementById("descricao-dica");
const { nome, telefone, oficio, descricao } = form.elements;

let prestadorId = null;

ligarMascaraTelefone(telefone);

// 04B: o erro do telefone aparece ao sair do campo, sem esperar o "Salvar".
telefone.addEventListener("blur", () => {
  if (telefone.value) marcarErro(telefone, erroDoTelefone(telefone.value));
});

function contar() {
  contador.textContent = `${descricao.value.length}/${descricao.maxLength} caracteres`;
}
descricao.addEventListener("input", contar);

// Preenche o formulário com os dados atuais.
function preencher(p, lista) {
  // Se a categoria do prestador foi desativada, ela some da lista, mas ele pode mantê-la.
  if (!lista.some((c) => c.id === p.categoria_id)) {
    lista = [{ id: p.categoria_id, oficio: p.oficio }, ...lista];
  }
  oficio.replaceChildren(...lista.map((c) => new Option(c.oficio, c.id)));
  oficio.value = String(p.categoria_id);
  nome.value = p.nome;
  telefone.value = formatarTelefone(p.telefone);
  descricao.value = p.descricao ?? "";
  contar();
  campos.disabled = false;
  botao.disabled = false;
}

ligarFormulario(form, {
  textoEnviando: "Salvando…",
  validar() {
    marcarErro(nome, nome.value.trim() ? "" : "Informe seu nome.");
    marcarErro(telefone, erroDoTelefone(telefone.value));
    marcarErro(oficio, oficio.value ? "" : "Selecione seu ofício.");
  },
  async enviar() {
    try {
      await atualizarPerfil(prestadorId, {
        nome: nome.value.trim(),
        telefone: soDigitos(telefone.value),
        categoria_id: Number(oficio.value),
        descricao: descricao.value,
      });
    } catch (e) {
      if (e.status === 401) {
        location.replace("/");
        return true;
      }
      throw e; // a mensagem do servidor aparece acima do botão
    }
    guardarAviso("Perfil atualizado.");
    location.replace("/prestador/perfil"); // "voltar" do navegador não reabre o formulário
    return true;
  },
});

async function carregar() {
  try {
    const usuario = await conferirSessao();
    if (!usuario) return;
    if (usuario.prestador_id == null) {
      mostrarMensagem("Sua conta ainda não tem perfil de prestador. Fale com a administração.", true);
      return;
    }
    prestadorId = usuario.prestador_id;
    const [p, lista] = await Promise.all([buscarPrestador(prestadorId), categorias()]);
    preencher(p, lista);
  } catch (e) {
    if (e.status === 401) {
      location.replace("/");
      return;
    }
    mostrarMensagem(`${e.message} Recarregue a página para tentar de novo.`, true);
  }
}

carregar();
