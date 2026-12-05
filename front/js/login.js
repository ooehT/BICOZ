import { INICIO, guardarAviso, lerAviso, login } from "./api.js";
import {
  erroDoEmail, ligarFormulario, marcarErro, mostrarMensagem, sairSeLogado,
} from "./formulario.js";

const form = document.getElementById("form-login");
const { email, senha } = form.elements;

ligarFormulario(form, {
  textoEnviando: "Entrando…",
  validar() {
    marcarErro(email, erroDoEmail(email.value));
    marcarErro(senha, senha.value ? "" : "Informe sua senha.");
  },
  async enviar() {
    const { usuario, aviso } = await login(
      email.value.trim(), senha.value, form.elements.papel.value,
    );
    guardarAviso(aviso);
    location.replace(INICIO[usuario.papel]);
    return true;
  },
});

// "Criar conta" abre com o mesmo perfil selecionado aqui.
document.getElementById("criar-conta").addEventListener("click", (evento) => {
  evento.currentTarget.search = `?papel=${form.elements.papel.value}`;
});

mostrarMensagem(lerAviso());
sairSeLogado();
