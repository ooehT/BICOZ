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
    ("Gás", "Gás", "🔥", 1),
    ("Chaveiro", "Chaveiro", "🔑", 1),
    ("Frete", "Frete", "🚚", 1),
    ("Faxina", "Faxina", "🧹", 0),
]

STATUS_VALIDOS = ("disponivel", "ocupado")
PAPEIS = ("morador", "prestador", "admin")

# [0-9] em vez de \d: \d também aceita dígitos de outros alfabetos.
TELEFONE_RE = re.compile(r"[0-9]{2}9[0-9]{8}")  # DDD + 9XXXX-XXXX (tela 04)
ID_RE = re.compile(r"[0-9]{1,19}")
EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")
ID_MAX = 2**63 - 1  # maior INTEGER do SQLite
NOME_MAX = 100
CATEGORIA_MAX = 40
ICONE_MAX = 8
DESCRICAO_MAX = 500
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
            for ordem, (nome, oficio, icone, _) in enumerate(CATEGORIAS_PADRAO, 1):
                conn.execute(
                    """UPDATE OR IGNORE categorias SET nome = ?, icone = ?, ordem = ?
                       WHERE oficio = ?""",
                    (nome, icone, ordem, oficio),
                )
            _inserir_categorias_padrao(conn)  # só as que ainda não existem
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def init_db(conn):
    _migrar(conn)
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    # Só em banco novo: senão, uma categoria renomeada pelo Admin (tela 05)
    # voltaria com o nome antigo a cada reinício.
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


def validar_icone(icone):
    # Emojis compostos usam U+200D, que não conta como imprimível.
    limpo = icone.replace("\u200d", "") if isinstance(icone, str) else icone
    validar_texto(limpo, "Ícone", ICONE_MAX)
    return icone.strip()


def validar_descricao(descricao):
    """Texto opcional; pode ter várias linhas."""
    if descricao is None:
        return ""
    if not isinstance(descricao, str):
        raise ErroValidacao("Descrição inválida.")
    descricao = descricao.replace("\r\n", "\n").strip()
    if len(descricao) > DESCRICAO_MAX:
        raise ErroValidacao(f"Descrição deve ter até {DESCRICAO_MAX} caracteres.")
    if not descricao.replace("\n", "").replace("\u200d", "").isprintable():
        raise ErroValidacao("Descrição contém caracteres inválidos.")
    return descricao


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


def _validar_nome_categoria(conn, nome, categoria_id=None):
    nome = validar_texto(nome, "Nome", CATEGORIA_MAX)
    # casefold: o NOCASE do SQLite não trata letras acentuadas.
    for c in listar_categorias(conn, apenas_ativas=False):
        if c["id"] != categoria_id and c["nome"].casefold() == nome.casefold():
            raise ErroConflito("Já existe uma categoria com este nome.")
    return nome


def criar_categoria(conn, nome, icone, oficio=None):
    """Cria categoria ativa, no fim da lista (H06). Sem ofício, usa o próprio nome."""
    nome = _validar_nome_categoria(conn, nome)
    icone = validar_icone(icone)
    oficio = validar_texto(nome if oficio is None else oficio, "Ofício", CATEGORIA_MAX)
    cur = conn.execute(
        "INSERT INTO categorias (nome, oficio, icone) VALUES (?, ?, ?)", (nome, oficio, icone)
    )
    conn.commit()
    return buscar_categoria(conn, cur.lastrowid)


def atualizar_categoria(conn, categoria_id, dados):
    """Altera só os campos presentes em dados: nome, oficio, icone, ativa (H06).
    Retorna a categoria atualizada ou None se não existir."""
    if buscar_categoria(conn, categoria_id) is None:
        return None
    campos = {}
    if "nome" in dados:
        campos["nome"] = _validar_nome_categoria(conn, dados["nome"], categoria_id)
    if "oficio" in dados:
        campos["oficio"] = validar_texto(dados["oficio"], "Ofício", CATEGORIA_MAX)
    if "icone" in dados:
        campos["icone"] = validar_icone(dados["icone"])
    if "ativa" in dados:
        if not isinstance(dados["ativa"], int) or dados["ativa"] not in (0, 1):
            raise ErroValidacao("Campo 'ativa' deve ser true ou false.")
        campos["ativa"] = int(dados["ativa"])
    if not campos:
        raise ErroValidacao("Informe nome, oficio, icone ou ativa.")
    # Os nomes das colunas vêm só das chaves acima, nunca da requisição.
    colunas = ", ".join(f"{c} = ?" for c in campos)
    conn.execute(f"UPDATE categorias SET {colunas} WHERE id = ?", (*campos.values(), categoria_id))
    conn.commit()
    return buscar_categoria(conn, categoria_id)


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
    """Só a conta, sem nome, telefone nem perfil (usado para o admin)."""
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


def buscar_prestador(conn, prestador_id):
    row = conn.execute(
        """SELECT p.id, p.nome, p.telefone, p.descricao, p.status, p.atualizado_em,
                  c.id AS categoria_id, c.nome AS categoria, c.oficio
           FROM prestadores p JOIN categorias c ON c.id = p.categoria_id
           WHERE p.id = ?""",
        (prestador_id,),
    ).fetchone()
    return dict(row) if row else None


def listar_prestadores(conn, categoria_id=None, apenas_disponiveis=False):
    """Lista com disponíveis primeiro (H03), filtro por categoria (H04) e por
    disponibilidade (H07). 'ocultados' é quantos ocupados o filtro escondeu.
    Telefone e descrição ficam só no detalhe do prestador (H05).
    Prestadores de categoria desativada não aparecem (H06)."""
    sql = """SELECT p.id, p.nome, p.status, p.atualizado_em,
                    c.id AS categoria_id, c.nome AS categoria, c.oficio
             FROM prestadores p JOIN categorias c ON c.id = p.categoria_id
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
