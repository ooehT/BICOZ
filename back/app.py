import mimetypes
import os
import secrets
from functools import wraps
from pathlib import Path

import click
from flask import Flask, g, jsonify, request, session
from werkzeug.exceptions import HTTPException

import db

FRONT = Path(__file__).resolve().parent.parent / "front"

# No Windows, o registro pode dizer que .js é text/plain, e o navegador recusaria os módulos.
mimetypes.add_type("text/javascript", ".js")

MENSAGENS_HTTP = {
    404: "Recurso não encontrado.",
    405: "Método não permitido.",
    413: "Requisição grande demais.",
    500: "Erro interno do servidor.",
}


def corpo_json():
    """Corpo da requisição como dict. Sem corpo = {}; JSON inválido = erro 400."""
    if not request.get_data():
        return {}
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise db.ErroValidacao("O corpo da requisição deve ser um objeto JSON.")
    return d


def ler_booleano(nome):
    valor = request.args.get(nome, "false").lower()
    if valor not in ("0", "1", "true", "false"):
        raise db.ErroValidacao(f"Parâmetro '{nome}' deve ser true ou false.")
    return valor in ("1", "true")


def create_app(database="bicoz.db"):
    app = Flask(__name__, static_folder=FRONT, static_url_path="/static")
    app.config.update(
        DATABASE=database,
        # Sem a variável de ambiente, as sessões caem a cada reinício do servidor.
        SECRET_KEY=os.environ.get("BICOZ_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=16 * 1024,
    )

    conn = db.conectar(database)
    try:
        db.init_db(conn)
    finally:
        conn.close()

    def get_conn():
        if "conn" not in g:
            g.conn = db.conectar(app.config["DATABASE"])
        return g.conn

    @app.teardown_appcontext
    def fechar(_exc):
        conn = g.pop("conn", None)
        if conn is not None:
            conn.close()

    @app.errorhandler(db.ErroValidacao)
    def erro_validacao(e):
        return jsonify(erro=str(e)), 400

    @app.errorhandler(db.ErroConflito)
    def erro_conflito(e):
        return jsonify(erro=str(e)), 409

    @app.errorhandler(HTTPException)
    def erro_http(e):
        return jsonify(erro=MENSAGENS_HTTP.get(e.code, e.description)), e.code

    def exige_login(*papeis):
        """Exige sessão ativa e, se informado, um dos papéis. Preenche g.usuario."""

        def decorador(rota):
            @wraps(rota)
            def protegida(*args, **kwargs):
                uid = session.get("usuario_id")
                g.usuario = db.buscar_usuario(get_conn(), uid) if uid else None
                # A senha foi redefinida depois deste login: a sessão não vale mais.
                if g.usuario and session.get("marca") != db.marca_da_senha(get_conn(), uid):
                    g.usuario = None
                if g.usuario and g.usuario["papel"] not in db.PAPEIS:  # admin antigo
                    g.usuario = None
                if g.usuario is None:
                    return jsonify(erro="Faça login para continuar."), 401
                if papeis and g.usuario["papel"] not in papeis:
                    return jsonify(erro="Você não tem permissão para esta ação."), 403
                return rota(*args, **kwargs)

            return protegida

        return decorador

    # Páginas do front. O acesso aos dados é controlado nas rotas /api.
    @app.get("/")
    def pagina_login():
        return app.send_static_file("login.html")

    @app.get("/criar-conta")
    def pagina_criar_conta():
        return app.send_static_file("criar-conta.html")

    @app.get("/esqueci-senha")
    def pagina_esqueci_senha():
        return app.send_static_file("esqueci-senha.html")

    @app.get("/servicos")
    def pagina_servicos():
        return app.send_static_file("servicos.html")

    @app.get("/prestador")
    def pagina_prestador():
        return app.send_static_file("painel-prestador.html")

    @app.get("/prestador/perfil")
    def pagina_perfil_prestador():
        return app.send_static_file("perfil-prestador.html")

    @app.get("/prestador/perfil/editar")
    def pagina_editar_perfil():
        return app.send_static_file("editar-perfil.html")

    # Tela 00 — contas e login.
    @app.post("/api/usuarios")
    def criar_usuario():
        d = corpo_json()
        if d.get("papel") not in ("morador", "prestador"):
            raise db.ErroValidacao("Perfil deve ser 'morador' ou 'prestador'.")
        u = db.criar_conta(
            get_conn(), d.get("email"), d.get("senha"), d["papel"], d.get("telefone"),
            d.get("nome"), d.get("categoria_id"),  # categoria_id: só para prestador
        )
        return jsonify(u), 201

    # O papel vem sempre do banco. O seletor da tela ("papel", opcional) só gera
    # um aviso quando não bate com a conta.
    @app.post("/api/login")
    def login():
        d = corpo_json()
        if not d.get("email") or not d.get("senha"):
            raise db.ErroValidacao("Informe e-mail e senha.")
        u = db.autenticar(get_conn(), d["email"], d["senha"])
        if u is None:
            return jsonify(erro="E-mail ou senha incorretos."), 401
        # Contas de admin de versões anteriores não têm mais tela.
        if u["papel"] not in db.PAPEIS:
            return jsonify(erro="Esta conta não tem acesso ao BICOZ."), 403
        session.clear()
        session["usuario_id"] = u["id"]
        session["marca"] = db.marca_da_senha(get_conn(), u["id"])
        aviso = None
        if d.get("papel") and d["papel"] != u["papel"]:
            aviso = f"Esta conta é de {u['papel']}. Você entrou como {u['papel']}."
        return jsonify(usuario=u, aviso=aviso)

    @app.post("/api/logout")
    def logout():
        session.clear()
        return "", 204

    @app.get("/api/me")
    @exige_login()
    def me():
        return jsonify(g.usuario)

    # Issue #4 — lista predefinida de ofícios (alimenta o formulário H02 e os filtros H04)
    @app.get("/api/categorias")
    def categorias():
        return jsonify(db.listar_categorias(get_conn()))

    # H03, H04, H07 — ?categoria_id=1&apenas_disponiveis=true (ambos opcionais)
    @app.get("/api/prestadores")
    @exige_login()
    def listar_prestadores():
        categoria_id = request.args.get("categoria_id")
        if categoria_id is not None:
            categoria_id = db.validar_id(categoria_id, "Categoria inválida.")
        return jsonify(
            db.listar_prestadores(get_conn(), categoria_id, ler_booleano("apenas_disponiveis"))
        )

    # Issue #4 — cadastro (reaproveitado pelo formulário da issue #3)
    @app.post("/api/prestadores")
    @exige_login("prestador")
    def criar_prestador():
        d = corpo_json()
        p = db.criar_prestador(
            get_conn(), d.get("nome"), d.get("telefone"), d.get("categoria_id"),
            g.usuario["id"], d.get("descricao"),
        )
        return jsonify(p), 201

    @app.get(f"/api/prestadores/<int(max={db.ID_MAX}):pid>")
    @exige_login()
    def obter_prestador(pid):
        p = db.buscar_prestador(get_conn(), pid)
        if p is None:
            return jsonify(erro="Prestador não encontrado."), 404
        return jsonify(p)

    # H08 — avaliações do prestador (painel 02). "pode_avaliar" é do usuário logado.
    @app.get(f"/api/prestadores/<int(max={db.ID_MAX}):pid>/avaliacoes")
    @exige_login()
    def listar_avaliacoes(pid):
        r = db.listar_avaliacoes(get_conn(), pid)
        if r is None:
            return jsonify(erro="Prestador não encontrado."), 404
        return jsonify({**r, "pode_avaliar": db.pode_avaliar(get_conn(), pid, g.usuario)})

    # Body: {"nota": 1..5, "comentario": "opcional"}. Só morador.
    @app.post(f"/api/prestadores/<int(max={db.ID_MAX}):pid>/avaliacoes")
    @exige_login("morador")
    def avaliar(pid):
        d = corpo_json()
        a = db.criar_avaliacao(get_conn(), pid, g.usuario["id"], d.get("nota"), d.get("comentario"))
        if a is None:
            return jsonify(erro="Prestador não encontrado."), 404
        return jsonify(a), 201

    def erro_se_nao_for_dono(pid):
        if db.buscar_prestador(get_conn(), pid) is None:
            return jsonify(erro="Prestador não encontrado."), 404
        if g.usuario["prestador_id"] != pid:
            return jsonify(erro="Você só pode alterar o seu próprio perfil."), 403
        return None

    # Telas 06 → 04 — salva o formulário inteiro. Só o próprio prestador.
    @app.put(f"/api/prestadores/<int(max={db.ID_MAX}):pid>")
    @exige_login("prestador")
    def editar_prestador(pid):
        d = corpo_json()
        erro = erro_se_nao_for_dono(pid)
        if erro:
            return erro
        return jsonify(db.atualizar_prestador(
            get_conn(), pid, d.get("nome"), d.get("telefone"), d.get("categoria_id"),
            d.get("descricao"),
        ))

    # Issue #1 — alterna/define status (H01). Só o próprio prestador.
    # Body opcional: {"status": "disponivel" | "ocupado"}. Sem body = toggle.
    @app.patch(f"/api/prestadores/<int(max={db.ID_MAX}):pid>/status")
    @exige_login("prestador")
    def alterar_status(pid):
        d = corpo_json()
        erro = erro_se_nao_for_dono(pid)
        if erro:
            return erro
        return jsonify(db.atualizar_status(get_conn(), pid, d.get("status")))

    # flask --app app redefinir-senha pessoa@exemplo.com
    @app.cli.command("redefinir-senha")
    @click.argument("email")
    @click.password_option("--senha", prompt="Nova senha", confirmation_prompt="Repita a senha")
    def redefinir_senha(email, senha):
        """Define uma nova senha para uma conta existente."""
        try:
            db.redefinir_senha(get_conn(), email, senha)
        except db.ErroValidacao as e:
            raise click.ClickException(str(e))
        click.echo("Senha redefinida. As sessões abertas desta conta foram encerradas.")

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
