// Máscara e validação de telefone. Mesmas regras e textos do back (validar_telefone em db.py).

export const soDigitos = (texto) => texto.replace(/[^0-9]/g, "");

// 31998765432 → (31) 99876-5432. Dígitos a mais não são cortados: viram erro de validação.
export function formatarTelefone(digitos) {
  if (!digitos) return "";
  if (digitos.length <= 2) return `(${digitos}`;
  const ddd = `(${digitos.slice(0, 2)}) `;
  if (digitos.length <= 7) return ddd + digitos.slice(2);
  return `${ddd}${digitos.slice(2, 7)}-${digitos.slice(7)}`;
}

export function erroDoTelefone(texto) {
  const digitos = soDigitos(texto);
  if (!digitos) return "Informe seu telefone.";
  if (digitos.length !== 11) {
    return `Telefone inválido: informe 11 dígitos com DDD. Você digitou ${digitos.length}.`;
  }
  if (digitos[2] !== "9") {
    return "Telefone inválido: o número deve começar com 9 depois do DDD, no formato (DDD) 9XXXX-XXXX.";
  }
  return "";
}

export function ligarMascaraTelefone(input) {
  input.addEventListener("input", () => {
    // Número colado com o código do Brasil.
    const bruto = input.value.trim();
    const semPais = bruto.startsWith("+55");
    const valor = semPais ? bruto.slice(3) : input.value;
    // Guarda a posição do cursor contando dígitos, para poder editar no meio do número.
    const antes = semPais
      ? soDigitos(valor).length
      : soDigitos(valor.slice(0, input.selectionStart)).length;
    input.value = formatarTelefone(soDigitos(valor));
    let posicao = 0;
    for (let vistos = 0; vistos < antes; posicao++) {
      if (/[0-9]/.test(input.value[posicao])) vistos++;
    }
    input.setSelectionRange(posicao, posicao);
  });
}
