// Como um prestador aparece nas telas (01, 01B; depois 02 e 06).

const CORES_AVATAR = ["#f59e0b", "#8b5cf6", "#0ea5e9", "#ec4899", "#14b8a6"];

// "Carlos Souza" → "CS"; usa o primeiro e o último nome.
export function iniciais(nome) {
  const partes = nome.trim().split(/\s+/);
  const ultimas = partes.length > 1 ? [partes[0], partes.at(-1)] : [partes[0]];
  return ultimas.map((p) => [...p][0] ?? "").join("").toUpperCase();
}

// A cor depende do id, então não muda entre telas nem entre atualizações.
export function pintarAvatar(avatar, prestador) {
  avatar.textContent = iniciais(prestador.nome);
  if (prestador.status === "disponivel") {
    avatar.style.backgroundColor = CORES_AVATAR[prestador.id % CORES_AVATAR.length];
  }
}

export function pintarBadge(badge, status) {
  const ocupado = status === "ocupado";
  badge.textContent = ocupado ? "Ocupado" : "Disponível";
  badge.classList.toggle("badge--ocupado", ocupado);
}
