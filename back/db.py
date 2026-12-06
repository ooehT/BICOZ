import hashlib
import re
import sqlite3
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

SCHEMA = Path(__file__).with_name("schema.sql")

# Categorias na ordem das telas 01 e 05: (serviço, ofício, ícone, ativa).
CATEGORIAS_PADRAO = [
    ("Elétrica", "Eletricista", "⚡", 1),
    ("Encanamento", "Encanador", "🔧", 1),
    ("Gás", "Entregador de gás", "🔥", 1),
    ("Chaveiro", "Chaveiro", "🔑", 1),
    ("Frete", "Frete", "🚚", 1),
    ("Faxina", "Faxina", "🧹", 0),
]

STATUS_VALIDOS = ("disponivel", "ocupado")
PAPEIS = ("morador", "prestador")

# [0-9] em vez de \d: \d também aceita dígitos de outros alfabetos.
TELEFONE_RE = re.compile(r"[0-9]{2}9[0-9]{8}")  # DDD + 9XXXX-XXXX (tela 04)
ID_RE = re.compile(r"[0-9]{1,19}")
EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
ID_MAX = 2**63 - 1  # maior INTEGER do SQLite
NOME_MAX = 100
DESCRICAO_MAX = 500
COMENTARIO_MAX = 300
NOTA_MIN, NOTA_MAX = 1, 5
HORAS_ENTRE_AVALIACOES = 24  # mesmo morador, mesmo prestador
AVALIACOES_POR_PAGINA = 10
EMAIL_MAX = 254
SENHA_MIN, SENHA_MAX = 8, 128

# Comparado quando o e-mail não existe, para o login levar o mesmo tempo nos dois casos.
_HASH_FICTICIO = generate_password_hash("conta-inexistente")


class ErroValidacao(ValueError):
    """Dados de entrada inválidos (HTTP 400)."""


class ErroConflito(ValueError):
    """Registro já existente (HTTP 409)."""


def conectar(caminho):
    conn = sqlite3.connect(caminho)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _falta_coluna(conn, tabela, coluna):
    """True se a tabela já existe (banco antigo) e ainda não tem a coluna."""
    colunas = [r["name"] for r in conn.execute(f"PRAGMA table_info({tabela})")]
    return bool(colunas) and coluna not in colunas


def _inserir_categorias_padrao(conn):
    conn.executemany(
        """INSERT OR IGNORE INTO categorias (nome, oficio, icone, ativa, ordem)
           VALUES (?, ?, ?, ?, ?)""",
        [(*c, ordem) for ordem, c in enumerate(CATEGORIAS_PADRAO, 1)],
    )


def _migrar(conn):
    """Atualiza bancos de versões anteriores, tudo ou nada."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Antes do login não havia prestadores.usuario_id.
        if _falta_coluna(conn, "prestadores", "usuario_id"):
            conn.execute(
                "ALTER TABLE prestadores ADD COLUMN usuario_id INTEGER REFERENCES usuarios(id)"
            )
        if _falta_coluna(conn, "prestadores", "descricao"):
            conn.execute("ALTER TABLE prestadores ADD COLUMN descricao TEXT NOT NULL DEFAULT ''")
        if _falta_coluna(conn, "usuarios", "telefone"):
            conn.execute(
                """ALTER TABLE usuarios ADD COLUMN telefone TEXT
                   CHECK (length(telefone) = 11 AND telefone NOT GLOB '*[^0-9]*'
                          AND substr(telefone, 3, 1) = '9')"""
            )
        if _falta_coluna(conn, "usuarios", "nome"):
            conn.execute(
                "ALTER TABLE usuarios ADD COLUMN nome TEXT CHECK (length(trim(nome)) > 0)"
            )
        # Antes, categorias.nome guardava o ofício ("Eletricista"). Os ids não mudam,
        # então os prestadores continuam vinculados.
        if _falta_coluna(conn, "categorias", "oficio"):
            conn.execute("ALTER TABLE categorias ADD COLUMN oficio TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE categorias ADD COLUMN ordem INTEGER NOT NULL DEFAULT 999")
            conn.execute("UPDATE categorias SET oficio = nome")
            # Procura também pelo nome: o ofício de Gás era "Gás" naquela época.
            for ordem, (nome, oficio, icone, _) in enumerate(CATEGORIAS_PADRAO, 1):
                conn.execute(
                    """UPDATE OR IGNORE categorias SET nome = ?, icone = ?, ordem = ?
                       WHERE oficio IN (?, ?)""",
                    (nome, icone, ordem, oficio, nome),
                )
            _inserir_categorias_padrao(conn)  # só as que ainda não existem
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def init_db(conn):
    _migrar(conn)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    # Bancos criados antes de 06/12/2026 tinham "Gás" também como ofício. Só troca
    # se ainda estiver como veio; um ofício alterado no banco fica como está.
    conn.execute(
        "UPDATE categorias SET oficio = 'Entregador de gás' WHERE nome = 'Gás' AND oficio = 'Gás'"
    )
    # Só em banco novo: senão, uma categoria alterada no banco voltaria
    # com o nome antigo a cada reinício.
    if conn.execute("SELECT 1 FROM categorias").fetchone() is None:
        _inserir_categorias_padrao(conn)
    conn.commit()


# ---------- validação (RNF03) ----------


def validar_texto(valor, campo, maximo):
    """Texto obrigatório de uma linha."""
    valor = valor.strip() if isinstance(valor, str) else ""
    if not valor:
        raise ErroValidacao(f"{campo} é obrigatório.")
    # isprintable também barra caracteres que não podem ser codificados em UTF-8.
    if len(valor) > maximo or not valor.isprintable():
        raise ErroValidacao(f"{campo} inválido: use até {maximo} caracteres, sem quebras de linha.")
    return valor


def validar_texto_longo(valor, campo, maximo):
    """Texto opcional; pode ter várias linhas."""
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ErroValidacao(f"{campo} inválido.")
    valor = valor.replace("\r\n", "\n").strip()
    if len(valor) > maximo:
        raise ErroValidacao(f"{campo} deve ter até {maximo} caracteres.")
    if not valor.replace("\n", "").replace("\u200d", "").isprintable():
        raise ErroValidacao(f"{campo} contém caracteres inválidos.")
    return valor


def validar_descricao(descricao):
    return validar_texto_longo(descricao, "Descrição", DESCRICAO_MAX)


def validar_telefone(telefone):
    """Recebe só os dígitos; a máscara (31) 99876-5432 é da interface."""
    if isinstance(telefone, str) and TELEFONE_RE.fullmatch(telefone):
        return telefone
    digitos = len(re.findall(r"[0-9]", telefone)) if isinstance(telefone, str) else 0
    if digitos == 11 and len(telefone) == 11:
        raise ErroValidacao(
            "Telefone inválido: o número deve começar com 9 depois do DDD, "
            "no formato (DDD) 9XXXX-XXXX."
        )
    if digitos == 11:
        raise ErroValidacao("Telefone inválido: envie só os 11 dígitos, sem espaços ou símbolos.")
    # Mesmo texto da tela 04B.
    raise ErroValidacao(
        f"Telefone inválido: informe 11 dígitos com DDD. Você digitou {digitos}."
    )


def validar_id(valor, mensagem):
    """Aceita inteiro ou texto só com dígitos (query string, <select> de formulário)."""
    if isinstance(valor, str) and ID_RE.fullmatch(valor):
        valor = int(valor)
    if not isinstance(valor, int) or isinstance(valor, bool) or not 0 < valor <= ID_MAX:
        raise ErroValidacao(mensagem)
    return valor


def validar_email(email):
    email = email.strip().lower() if isinstance(email, str) else ""
    if len(email) > EMAIL_MAX or not EMAIL_RE.fullmatch(email):
        raise ErroValidacao("E-mail inválido.")
    return email


def validar_senha(senha):
    if not isinstance(senha, str) or not SENHA_MIN <= len(senha) <= SENHA_MAX:
        raise ErroValidacao(f"Senha deve ter de {SENHA_MIN} a {SENHA_MAX} caracteres.")
    # isprintable também barra caracteres que não podem ser codificados em UTF-8.
    if not senha.isprintable():
        raise ErroValidacao("Senha contém caracteres inválidos.")
    return senha


# ---------- categorias ----------


def listar_categorias(conn, apenas_ativas=True):
    sql = "SELECT id, nome, oficio, icone, ativa FROM categorias"
    if apenas_ativas:
        sql += " WHERE ativa = 1"
    return [dict(r) for r in conn.execute(sql + " ORDER BY ordem, id")]


def buscar_categoria(conn, categoria_id):
    row = conn.execute(
        "SELECT id, nome, oficio, icone, ativa FROM categorias WHERE id = ?", (categoria_id,)
    ).fetchone()
    return dict(row) if row else None


# ---------- usuários ----------


def _inserir_usuario(conn, email, senha, papel, telefone=None, nome=None):
    """Não faz commit. Dados já validados."""
    if papel not in PAPEIS:
        raise ErroValidacao("Perfil inválido.")
    try:
        cur = conn.execute(
            """INSERT INTO usuarios (email, senha_hash, papel, telefone, nome)
               VALUES (?, ?, ?, ?, ?)""",
            (email, generate_password_hash(senha), papel, telefone, nome),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ErroConflito("Já existe uma conta com este e-mail.") from None
    return cur.lastrowid


def criar_usuario(conn, email, senha, papel):
    """Só a conta, sem nome, telefone nem perfil (usado pelos testes)."""
    uid = _inserir_usuario(conn, validar_email(email), validar_senha(senha), papel)
    conn.commit()
    return buscar_usuario(conn, uid)


def criar_conta(conn, email, senha, papel, telefone, nome, categoria_id=None):
    """Tela "Criar conta". Morador: conta com nome e telefone. Prestador: conta e
    perfil profissional (nome, telefone, ofício) juntos, ou nenhum dos dois."""
    email = validar_email(email)
    senha = validar_senha(senha)
    telefone = validar_telefone(telefone)
    nome = validar_texto(nome, "Nome", NOME_MAX)
    if papel == "prestador":
        categoria_id = _validar_oficio(conn, categoria_id)
        uid = _inserir_usuario(conn, email, senha, papel)
        try:
            _inserir_prestador(conn, nome, telefone, categoria_id, uid)
        except BaseException:
            conn.rollback()
            raise
    else:
        uid = _inserir_usuario(conn, email, senha, papel, telefone, nome)
    conn.commit()
    return buscar_usuario(conn, uid)


def buscar_usuario(conn, usuario_id):
    """Dados públicos da conta (nunca inclui o hash da senha)."""
    row = conn.execute(
        """SELECT u.id, u.email, u.papel, p.id AS prestador_id,
                  COALESCE(p.nome, u.nome) AS nome,
                  COALESCE(p.telefone, u.telefone) AS telefone
           FROM usuarios u LEFT JOIN prestadores p ON p.usuario_id = u.id
           WHERE u.id = ?""",
        (usuario_id,),
    ).fetchone()
    return dict(row) if row else None


def autenticar(conn, email, senha):
    """Retorna o usuário se e-mail e senha conferem; senão, None."""
    try:
        email = validar_email(email)
        senha = validar_senha(senha)
    except ErroValidacao:
        return None  # nenhuma conta pode ter esses dados
    row = conn.execute(
        "SELECT id, senha_hash FROM usuarios WHERE email = ?", (email,)
    ).fetchone()
    confere = check_password_hash(row["senha_hash"] if row else _HASH_FICTICIO, senha)
    return buscar_usuario(conn, row["id"]) if row and confere else None


def redefinir_senha(conn, email, senha):
    """Troca a senha da conta; as sessões abertas dela deixam de valer."""
    email = validar_email(email)
    senha = validar_senha(senha)
    cur = conn.execute(
        "UPDATE usuarios SET senha_hash = ? WHERE email = ?",
        (generate_password_hash(senha), email),
    )
    conn.commit()
    if cur.rowcount == 0:
        raise ErroValidacao("Não existe conta com este e-mail.")


def marca_da_senha(conn, usuario_id):
    """Muda sempre que a senha muda. Guardada na sessão para encerrá-la na troca."""
    row = conn.execute("SELECT senha_hash FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    return hashlib.sha256(row["senha_hash"].encode()).hexdigest()[:16] if row else None


# ---------- prestadores ----------


def _validar_oficio(conn, categoria_id, categoria_atual=None):
    """Só categorias ativas, ou a que o prestador já tinha."""
    erro = "Ofício inválido: selecione uma categoria da lista."
    categoria_id = validar_id(categoria_id, erro)
    cat = buscar_categoria(conn, categoria_id)
    if cat is None or (not cat["ativa"] and categoria_id != categoria_atual):
        raise ErroValidacao(erro)
    return categoria_id


def _inserir_prestador(conn, nome, telefone, categoria_id, usuario_id, descricao=""):
    """Não faz commit. Dados já validados."""
    try:
        cur = conn.execute(
            """INSERT INTO prestadores (nome, telefone, categoria_id, usuario_id, descricao)
               VALUES (?, ?, ?, ?, ?)""",
            (nome, telefone, categoria_id, usuario_id, descricao),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ErroConflito("Esta conta já tem um perfil profissional.") from None
    return cur.lastrowid


def criar_prestador(conn, nome, telefone, categoria_id, usuario_id=None, descricao=""):
    """Cria prestador (começa 'ocupado'). Valida telefone e categoria (RNF03)."""
    nome = validar_texto(nome, "Nome", NOME_MAX)
    telefone = validar_telefone(telefone)
    categoria_id = _validar_oficio(conn, categoria_id)
    descricao = validar_descricao(descricao)
    pid = _inserir_prestador(conn, nome, telefone, categoria_id, usuario_id, descricao)
    conn.commit()
    return buscar_prestador(conn, pid)


def atualizar_prestador(conn, prestador_id, nome, telefone, categoria_id, descricao=""):
    """Salva o formulário da tela 04 (aberto pela 06); não mexe no status.
    Retorna o prestador atualizado ou None se não existir."""
    atual = buscar_prestador(conn, prestador_id)
    if atual is None:
        return None
    nome = validar_texto(nome, "Nome", NOME_MAX)
    telefone = validar_telefone(telefone)
    categoria_id = _validar_oficio(conn, categoria_id, atual["categoria_id"])
    descricao = validar_descricao(descricao)
    conn.execute(
        """UPDATE prestadores
           SET nome = ?, telefone = ?, categoria_id = ?, descricao = ?,
               atualizado_em = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
           WHERE id = ?""",
        (nome, telefone, categoria_id, descricao, prestador_id),
    )
    conn.commit()
    return buscar_prestador(conn, prestador_id)


# H08: média (1 casa decimal; None sem avaliações) e total de cada prestador.
_COLUNAS_AVALIACAO = "r.nota_media, COALESCE(r.total_avaliacoes, 0) AS total_avaliacoes"
_JUNTA_AVALIACAO = """LEFT JOIN (SELECT prestador_id, ROUND(AVG(nota), 1) AS nota_media,
                                    COUNT(*) AS total_avaliacoes
                             FROM avaliacoes GROUP BY prestador_id) r
                      ON r.prestador_id = p.id"""


def buscar_prestador(conn, prestador_id):
    row = conn.execute(
        f"""SELECT p.id, p.nome, p.telefone, p.descricao, p.status, p.atualizado_em,
                  c.id AS categoria_id, c.nome AS categoria, c.oficio, {_COLUNAS_AVALIACAO}
           FROM prestadores p JOIN categorias c ON c.id = p.categoria_id
           {_JUNTA_AVALIACAO}
           WHERE p.id = ?""",
        (prestador_id,),
    ).fetchone()
    return dict(row) if row else None


def listar_prestadores(conn, categoria_id=None, apenas_disponiveis=False):
    """Lista com disponíveis primeiro (H03), filtro por categoria (H04) e por
    disponibilidade (H07). 'ocultados' é quantos ocupados o filtro escondeu.
    Telefone e descrição ficam só no detalhe do prestador (H05).
    Prestadores de categoria desativada não aparecem (H06)."""
    sql = f"""SELECT p.id, p.nome, p.status, p.atualizado_em,
                    c.id AS categoria_id, c.nome AS categoria, c.oficio, {_COLUNAS_AVALIACAO}
             FROM prestadores p JOIN categorias c ON c.id = p.categoria_id
             {_JUNTA_AVALIACAO}
             WHERE c.ativa = 1"""
    params = ()
    if categoria_id is not None:
        if buscar_categoria(conn, categoria_id) is None:
            raise ErroValidacao("Categoria inexistente.")
        sql += " AND c.id = ?"
        params = (categoria_id,)
    sql += " ORDER BY p.status = 'ocupado', p.nome COLLATE NOCASE, p.id"
    todos = [dict(r) for r in conn.execute(sql, params)]
    visiveis = [p for p in todos if not apenas_disponiveis or p["status"] == "disponivel"]
    return {"prestadores": visiveis, "ocultados": len(todos) - len(visiveis)}


def atualizar_status(conn, prestador_id, novo_status=None):
    """Define o status; se novo_status for None, alterna (toggle).
    Retorna o prestador atualizado ou None se não existir."""
    if novo_status is not None and novo_status not in STATUS_VALIDOS:
        raise ErroValidacao("Status deve ser 'disponivel' ou 'ocupado'.")
    atual = conn.execute(
        "SELECT status FROM prestadores WHERE id = ?", (prestador_id,)
    ).fetchone()
    if atual is None:
        return None
    if novo_status is None:
        novo_status = "ocupado" if atual["status"] == "disponivel" else "disponivel"
    conn.execute(
        """UPDATE prestadores
           SET status = ?, atualizado_em = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
           WHERE id = ?""",
        (novo_status, prestador_id),
    )
    conn.commit()
    return buscar_prestador(conn, prestador_id)


# ---------- avaliações (H08) ----------


def _avaliou_recentemente(conn, prestador_id, usuario_id):
    return conn.execute(
        """SELECT 1 FROM avaliacoes
           WHERE prestador_id = ? AND usuario_id = ?
             AND criado_em > strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)""",
        (prestador_id, usuario_id, f"-{HORAS_ENTRE_AVALIACOES} hours"),
    ).fetchone() is not None


def pode_avaliar(conn, prestador_id, usuario):
    """Só morador, e no máximo uma vez a cada HORAS_ENTRE_AVALIACOES por prestador."""
    return usuario["papel"] == "morador" and not _avaliou_recentemente(
        conn, prestador_id, usuario["id"]
    )


def _primeiro_nome(nome):
    partes = (nome or "").split()
    return partes[0] if partes else "Morador"


def listar_avaliacoes(conn, prestador_id):
    """Média, total e as avaliações mais recentes (o autor aparece só pelo primeiro nome).
    Retorna None se o prestador não existir."""
    p = buscar_prestador(conn, prestador_id)
    if p is None:
        return None
    rows = conn.execute(
        """SELECT a.id, a.nota, a.comentario, a.criado_em, u.nome AS autor
           FROM avaliacoes a JOIN usuarios u ON u.id = a.usuario_id
           WHERE a.prestador_id = ?
           ORDER BY a.criado_em DESC, a.id DESC
           LIMIT ?""",
        (prestador_id, AVALIACOES_POR_PAGINA),
    )
    avaliacoes = [{**dict(r), "autor": _primeiro_nome(r["autor"])} for r in rows]
    return {"nota_media": p["nota_media"], "total": p["total_avaliacoes"], "avaliacoes": avaliacoes}


def criar_avaliacao(conn, prestador_id, usuario_id, nota, comentario=None):
    """Uma avaliação por atendimento: o mesmo morador só avalia o mesmo prestador
    de novo depois de HORAS_ENTRE_AVALIACOES. Retorna None se o prestador não existir."""
    # bool é subclasse de int: True não pode virar nota 1.
    if isinstance(nota, bool) or not isinstance(nota, int) or not NOTA_MIN <= nota <= NOTA_MAX:
        raise ErroValidacao(f"Escolha uma nota de {NOTA_MIN} a {NOTA_MAX} estrelas.")
    comentario = validar_texto_longo(comentario, "Comentário", COMENTARIO_MAX)
    if buscar_prestador(conn, prestador_id) is None:
        return None
    # IMMEDIATE: dois envios ao mesmo tempo não passam juntos pela checagem das 24 h.
    conn.execute("BEGIN IMMEDIATE")
    try:
        if _avaliou_recentemente(conn, prestador_id, usuario_id):
            raise ErroConflito(
                "Você já avaliou este prestador nas últimas 24 horas. "
                "Avalie de novo depois do próximo atendimento."
            )
        cur = conn.execute(
            """INSERT INTO avaliacoes (prestador_id, usuario_id, nota, comentario)
               VALUES (?, ?, ?, ?)""",
            (prestador_id, usuario_id, nota, comentario),
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    row = conn.execute(
        """SELECT a.id, a.nota, a.comentario, a.criado_em, u.nome AS autor
           FROM avaliacoes a JOIN usuarios u ON u.id = a.usuario_id WHERE a.id = ?""",
        (cur.lastrowid,),
    ).fetchone()
    return {**dict(row), "autor": _primeiro_nome(row["autor"])}

