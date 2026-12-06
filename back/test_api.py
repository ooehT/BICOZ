import os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import db
from app import create_app

SENHA = "senha-segura"


class BaseTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.addCleanup(os.remove, self.path)
        self.app = create_app(self.path)
        self.client = self.app.test_client()

    def conta(self, papel, email=None):
        """Cria uma conta sem perfil e devolve um cliente já logado nela."""
        email = email or f"{papel}@exemplo.com"
        c = self.app.test_client()
        conn = db.conectar(self.path)
        try:
            db.criar_usuario(conn, email, SENHA, papel)
        finally:
            conn.close()
        self.assertEqual(self.login(c, email).status_code, 200)
        return c

    def login(self, cliente, email, senha=SENHA, **kw):
        return cliente.post("/api/login", json={"email": email, "senha": senha, **kw})

    def novo(self, cliente, **kw):
        d = {"nome": "João", "telefone": "31999998888", "categoria_id": 1}
        d.update(kw)
        return cliente.post("/api/prestadores", json=d)

    def sql(self, comando):
        conn = sqlite3.connect(self.path)
        try:
            linhas = conn.execute(comando).fetchall()
            conn.commit()
            return linhas
        finally:
            conn.close()


class PaginasTest(BaseTest):
    def get(self, url):
        r = self.client.get(url)
        self.addCleanup(r.close)
        return r

    def test_paginas_existem(self):
        for url in ("/", "/criar-conta", "/esqueci-senha", "/servicos", "/prestador"):
            r = self.get(url)
            self.assertEqual((r.status_code, r.mimetype), (200, "text/html"), url)

    def test_lista_do_morador(self):
        self.assertIn("Serviços disponíveis", self.get("/servicos").get_data(as_text=True))

    def test_js_com_tipo_aceito_pelo_navegador(self):
        self.assertEqual(self.get("/static/js/login.js").mimetype, "text/javascript")

    def test_nao_serve_arquivos_do_back(self):
        for url in ("/static/../back/db.py", "/static/..%2fback/db.py", "/static/..%5cback%5cdb.py"):
            self.assertEqual(self.get(url).status_code, 404, url)


class CategoriasTest(BaseTest):
    def listar(self):
        return [(c["nome"], c["oficio"], c["icone"])
                for c in self.client.get("/api/categorias").get_json()]

    def test_categorias_na_ordem_dos_chips(self):
        self.assertEqual(self.listar(), [
            ("Elétrica", "Eletricista", "⚡"),
            ("Encanamento", "Encanador", "🔧"),
            ("Gás", "Entregador de gás", "🔥"),
            ("Chaveiro", "Chaveiro", "🔑"),
            ("Frete", "Frete", "🚚"),
        ])

    def test_oficio_de_gas_antigo_e_atualizado(self):
        self.sql("UPDATE categorias SET oficio = 'Gás' WHERE nome = 'Gás'")
        self.client = create_app(self.path).test_client()
        self.assertEqual(self.listar()[2][1], "Entregador de gás")

    def test_oficio_de_gas_alterado_no_banco_fica(self):
        self.sql("UPDATE categorias SET oficio = 'Gasista' WHERE nome = 'Gás'")
        self.client = create_app(self.path).test_client()
        self.assertEqual(self.listar()[2][1], "Gasista")

    def test_categoria_renomeada_nao_volta_ao_reiniciar(self):
        self.sql("UPDATE categorias SET nome = 'Botijão' WHERE nome = 'Gás'")
        self.client = create_app(self.path).test_client()
        nomes = [c[0] for c in self.listar()]
        self.assertEqual(nomes, ["Elétrica", "Encanamento", "Botijão", "Chaveiro", "Frete"])

    def test_categoria_nova_vai_para_o_fim(self):
        self.sql("INSERT INTO categorias (nome, oficio) VALUES ('Alvenaria', 'Pedreiro')")
        self.assertEqual(self.listar()[-1][:2], ("Alvenaria", "Pedreiro"))


class UsuariosTest(BaseTest):
    def criar(self, **kw):
        d = {"email": "ana@exemplo.com", "senha": SENHA, "papel": "morador",
             "nome": "Ana Lima", "telefone": "31998765432"}
        d.update(kw)
        return self.client.post("/api/usuarios", json=d)

    def criar_prestador(self, **kw):
        return self.criar(**{"papel": "prestador", "nome": "Carlos Souza", "categoria_id": 1, **kw})

    def test_morador_com_nome_e_telefone(self):
        u = self.criar(nome=" Ana Lima ", categoria_id=1).get_json()
        self.assertEqual((u["nome"], u["telefone"], u["prestador_id"]),
                         ("Ana Lima", "31998765432", None))
        self.assertEqual(self.sql("SELECT * FROM prestadores"), [])

    def test_nome_invalido_nos_dois_perfis(self):
        for nome in (None, "", "   ", "x" * 101, "a\nb", "\ud800", 1, []):
            self.assertEqual(self.criar(nome=nome).status_code, 400, ascii(nome))
            self.assertEqual(self.criar_prestador(nome=nome).status_code, 400, ascii(nome))
        self.assertEqual(self.sql("SELECT * FROM usuarios"), [])

    def test_prestador_ja_nasce_com_perfil(self):
        r = self.criar_prestador(categoria_id="1")  # <select> envia texto
        self.assertEqual(r.status_code, 201)
        self.login(self.client, "ana@exemplo.com")
        me = self.client.get("/api/me").get_json()
        p = self.client.get(f"/api/prestadores/{me['prestador_id']}").get_json()
        self.assertEqual((p["nome"], p["telefone"], p["oficio"], p["status"], p["descricao"]),
                         ("Carlos Souza", "31998765432", "Eletricista", "ocupado", ""))
        self.assertEqual(me["nome"], "Carlos Souza")
        # Nome e telefone em um lugar só: editar o perfil muda os da conta.
        self.client.put(f"/api/prestadores/{p['id']}", json={
            "nome": "Carlos", "telefone": "31911112222", "categoria_id": 1})
        me = self.client.get("/api/me").get_json()
        self.assertEqual((me["nome"], me["telefone"]), ("Carlos", "31911112222"))

    def test_telefone_invalido_nos_dois_perfis(self):
        for tel in (None, "", "3199876543", "319987654321", "31899998888", "(31) 99876-5432", 1):
            self.assertEqual(self.criar(telefone=tel).status_code, 400, tel)
            self.assertEqual(self.criar_prestador(telefone=tel).status_code, 400, tel)
        self.assertIn("Você digitou 10.", self.criar(telefone="3199876543").get_json()["erro"])

    def test_prestador_exige_oficio_e_nao_cria_pela_metade(self):
        for kw in ({"categoria_id": None}, {"categoria_id": 999},
                   {"categoria_id": 6}, {"categoria_id": ""}):
            self.assertEqual(self.criar_prestador(**kw).status_code, 400, kw)
        self.assertEqual(self.sql("SELECT * FROM usuarios"), [])
        self.assertEqual(self.criar_prestador().status_code, 201)
        self.assertEqual(self.criar_prestador(nome="Outro").status_code, 409)
        self.assertEqual(len(self.sql("SELECT * FROM prestadores")), 1)

    def test_criar_conta_nao_expoe_senha(self):
        r = self.criar()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(set(r.get_json()), {"id", "email", "papel", "prestador_id", "nome", "telefone"})

    def test_senha_gravada_como_hash(self):
        self.criar()
        self.assertNotIn(SENHA, self.sql("SELECT senha_hash FROM usuarios")[0][0])

    def test_email_invalido(self):
        for e in ("", "ana", "ana@", "ana@exemplo", "a b@exemplo.com", "ana@exemplo.com\nx",
                  "a" * 250 + "@exemplo.com", None, 1, []):
            self.assertEqual(self.criar(email=e).status_code, 400, e)

    def test_senha_invalida(self):
        for s in ("", "1234567", "x" * 129, "senha\ud800longa", None, 12345678, []):
            self.assertEqual(self.criar(senha=s).status_code, 400, ascii(s))

    def test_papel_invalido_e_admin_bloqueado(self):
        for p in ("admin", "outro", "", None, []):
            self.assertEqual(self.criar(papel=p).status_code, 400, p)

    def test_email_duplicado_ignora_maiusculas(self):
        self.assertEqual(self.criar().status_code, 201)
        self.assertEqual(self.criar(email=" ANA@Exemplo.com ").status_code, 409)

    def test_conta_de_admin_antiga_nao_entra(self):
        self.sql(f"""INSERT INTO usuarios (email, senha_hash, papel) VALUES
                     ('admin@exemplo.com', '{db.generate_password_hash(SENHA)}', 'admin')""")
        self.assertEqual(self.login(self.client, "admin@exemplo.com").status_code, 403)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

class RedefinirSenhaTest(BaseTest):
    NOVA = "nova-senha-123"

    def redefinir(self, email, senha=NOVA, entrada=None):
        args = ["redefinir-senha", email]
        if entrada is None:
            args += ["--senha", senha]
        return self.app.test_cli_runner().invoke(args=args, input=entrada)

    def test_troca_a_senha(self):
        self.conta("morador")
        self.assertEqual(self.redefinir(" MORADOR@exemplo.com").exit_code, 0)
        self.assertEqual(self.login(self.client, "morador@exemplo.com").status_code, 401)
        self.assertEqual(self.login(self.client, "morador@exemplo.com", self.NOVA).status_code, 200)

    def test_encerra_so_as_sessoes_da_conta(self):
        morador, prestador = self.conta("morador"), self.conta("prestador")
        self.redefinir("morador@exemplo.com")
        self.assertEqual(morador.get("/api/me").status_code, 401)
        self.assertEqual(morador.get("/api/prestadores").status_code, 401)
        self.assertEqual(prestador.get("/api/me").status_code, 200)
        self.login(morador, "morador@exemplo.com", self.NOVA)
        self.assertEqual(morador.get("/api/me").status_code, 200)

    def test_pede_a_senha_sem_mostrar(self):
        self.conta("morador")
        r = self.redefinir("morador@exemplo.com", entrada=f"{self.NOVA}\n{self.NOVA}\n")
        self.assertEqual(r.exit_code, 0)
        self.assertNotIn(self.NOVA, r.output)
        self.assertEqual(self.login(self.client, "morador@exemplo.com", self.NOVA).status_code, 200)

    def test_invalidos_nao_mudam_nada(self):
        morador = self.conta("morador")
        self.assertNotEqual(self.redefinir("ninguem@exemplo.com").exit_code, 0)
        self.assertNotEqual(self.redefinir("invalido").exit_code, 0)
        self.assertNotEqual(self.redefinir("morador@exemplo.com", "curta").exit_code, 0)
        self.assertEqual(morador.get("/api/me").status_code, 200)
        self.assertEqual(len(self.sql("SELECT 1 FROM usuarios")), 1)


class LoginTest(BaseTest):
    def setUp(self):
        super().setUp()
        self.morador = self.conta("morador")

    def test_login_me_logout(self):
        self.assertEqual(self.morador.get("/api/me").get_json()["email"], "morador@exemplo.com")
        self.assertEqual(self.morador.post("/api/logout").status_code, 204)
        self.assertEqual(self.morador.get("/api/me").status_code, 401)

    def test_login_ignora_maiusculas_no_email(self):
        self.assertEqual(self.login(self.client, " MORADOR@exemplo.com").status_code, 200)

    def test_credenciais_erradas_tem_mesma_resposta(self):
        a = self.login(self.client, "morador@exemplo.com", "senha-errada")
        b = self.login(self.client, "ninguem@exemplo.com")
        self.assertEqual((a.status_code, b.status_code), (401, 401))
        self.assertEqual(a.get_json(), b.get_json())
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_login_com_tipos_invalidos(self):
        for e, s in ((1, SENHA), (["x"], SENHA), ("\ud800", SENHA),
                     ("morador@exemplo.com", 1), ("morador@exemplo.com", "\ud800" * 8)):
            self.assertEqual(self.login(self.client, e, s).status_code, 401)

    def test_campos_vazios(self):
        self.assertEqual(self.login(self.client, "", "").status_code, 400)
        self.assertEqual(self.client.post("/api/login").status_code, 400)

    def test_seletor_diferente_gera_aviso_e_mantem_papel(self):
        r = self.login(self.client, "morador@exemplo.com", papel="prestador").get_json()
        self.assertEqual(r["usuario"]["papel"], "morador")
        self.assertIn("morador", r["aviso"])
        r = self.login(self.client, "morador@exemplo.com", papel="morador").get_json()
        self.assertIsNone(r["aviso"])

    def test_sessao_de_usuario_removido(self):
        self.sql("DELETE FROM usuarios")
        self.assertEqual(self.morador.get("/api/me").status_code, 401)


class PrestadorTest(BaseTest):
    def setUp(self):
        super().setUp()
        self.prestador = self.conta("prestador")

    def test_cadastro_valido_inicia_ocupado(self):
        r = self.novo(self.prestador)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["status"], "ocupado")
        me = self.prestador.get("/api/me").get_json()
        self.assertEqual(me["prestador_id"], r.get_json()["id"])

    def test_cadastro_exige_conta_de_prestador(self):
        self.assertEqual(self.novo(self.client).status_code, 401)
        self.assertEqual(self.novo(self.conta("morador")).status_code, 403)

    def test_um_perfil_por_conta(self):
        self.assertEqual(self.novo(self.prestador).status_code, 201)
        self.assertEqual(self.novo(self.prestador).status_code, 409)

    def test_nome_invalido(self):
        for nome in ("", "   ", "x" * 101, "a\nb", "\ud800", None, 1, ["João"]):
            self.assertEqual(self.novo(self.prestador, nome=nome).status_code, 400, ascii(nome))

    def test_telefone_invalido(self):
        arabes = "٣" * 11  # dígitos, mas não 0-9
        for tel in ("3199999888", "319999988889", "31 99999888", "abcdefghijk", None, 31999998888,
                    "31999998888\n", arabes, "31899998888", "00000000000", "93199998888"):
            self.assertEqual(self.novo(self.prestador, telefone=tel).status_code, 400, ascii(tel))

    def test_banco_recusa_telefone_sem_9(self):
        self.sql("INSERT INTO prestadores (nome, telefone, categoria_id)"
                 " VALUES ('A', '31999998888', 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql("INSERT INTO prestadores (nome, telefone, categoria_id)"
                     " VALUES ('B', '31899998888', 1)")

    def test_mensagem_do_telefone_como_na_tela_04b(self):
        for tel, trecho in (("3199876543", "Você digitou 10."), ("", "Você digitou 0."),
                            (None, "Você digitou 0."), ("(31) 99876-5432", "só os 11 dígitos"),
                            ("31899998888", "começar com 9 depois do DDD")):
            self.assertIn(trecho, self.novo(self.prestador, telefone=tel).get_json()["erro"])

    def test_descricao_opcional_com_varias_linhas(self):
        p = self.novo(self.prestador, descricao=" Pix \r\nSeg a sáb 👨\u200d🔧 ").get_json()
        self.assertEqual(p["descricao"], "Pix \nSeg a sáb 👨\u200d🔧")
        outro = self.conta("prestador", "outro@exemplo.com")
        self.assertEqual(self.novo(outro).get_json()["descricao"], "")

    def test_descricao_invalida(self):
        for d in ("x" * 501, "a\x00b", "\ud800", 1, []):
            self.assertEqual(self.novo(self.prestador, descricao=d).status_code, 400, ascii(d))

    def test_oficio_invalido(self):
        for cid in (999, 0, -1, None, True, 1.5, "abc", [], 2**70):
            self.assertEqual(self.novo(self.prestador, categoria_id=cid).status_code, 400, cid)

    def test_oficio_desativado(self):
        self.sql("UPDATE categorias SET ativa = 0 WHERE id = 1")
        self.assertEqual(self.novo(self.prestador).status_code, 400)

    def test_oficio_como_texto_do_formulario(self):
        self.assertEqual(self.novo(self.prestador, categoria_id="1").status_code, 201)

    def test_corpo_invalido(self):
        for corpo in ("{", "[]", '"x"', "null"):
            r = self.prestador.post("/api/prestadores", data=corpo, content_type="application/json")
            self.assertEqual(r.status_code, 400, corpo)

    def test_corpo_grande_demais(self):
        self.assertEqual(self.novo(self.prestador, nome="x" * 20000).status_code, 413)

    def test_detalhe_exige_login(self):
        pid = self.novo(self.prestador).get_json()["id"]
        self.assertEqual(self.client.get(f"/api/prestadores/{pid}").status_code, 401)
        r = self.conta("morador").get(f"/api/prestadores/{pid}")
        self.assertEqual(r.get_json()["telefone"], "31999998888")
        self.assertEqual(r.get_json()["oficio"], "Eletricista")


class EditarPerfilTest(BaseTest):
    def setUp(self):
        super().setUp()
        self.prestador = self.conta("prestador")
        self.pid = self.novo(self.prestador, descricao="antes").get_json()["id"]
        self.url = f"/api/prestadores/{self.pid}"

    def editar(self, cliente=None, **kw):
        d = {"nome": "Carlos Souza", "telefone": "31998765432", "categoria_id": 2,
             "descricao": "Aceito Pix"}
        d.update(kw)
        return (cliente or self.prestador).put(self.url, json=d)

    def test_salva_tudo_e_preserva_status(self):
        self.prestador.patch(self.url + "/status", json={"status": "disponivel"})
        self.assertEqual(self.editar().status_code, 200)
        p = self.conta("morador").get(self.url).get_json()
        self.assertEqual(
            (p["nome"], p["telefone"], p["oficio"], p["descricao"], p["status"]),
            ("Carlos Souza", "31998765432", "Encanador", "Aceito Pix", "disponivel"),
        )

    def test_dados_invalidos_nao_alteram_nada(self):
        for kw in ({"nome": ""}, {"telefone": "319987654"},
                   {"telefone": "31899998888"}, {"categoria_id": 999},
                   {"categoria_id": 6}, {"descricao": "x" * 501}):
            self.assertEqual(self.editar(**kw).status_code, 400, kw)
        p = self.prestador.get(self.url).get_json()
        self.assertEqual((p["nome"], p["descricao"]), ("João", "antes"))

    def test_so_o_dono_edita(self):
        outro = self.conta("prestador", "outro@exemplo.com")
        self.novo(outro)
        self.assertEqual(self.editar(self.app.test_client()).status_code, 401)
        self.assertEqual(self.editar(outro).status_code, 403)
        self.assertEqual(self.editar(self.conta("morador")).status_code, 403)
        self.assertEqual(self.prestador.put("/api/prestadores/999", json={}).status_code, 404)

    def test_mantem_oficio_que_foi_desativado(self):
        self.sql("UPDATE categorias SET ativa = 0 WHERE id = 1")
        self.assertEqual(self.editar(categoria_id=1).status_code, 200)


class CategoriaDesativadaTest(BaseTest):
    """Categoria com ativa = 0 (ex.: Faxina) some dos chips e da lista."""

    def test_desativar_tira_do_app_e_reativar_devolve(self):
        prestador = self.conta("prestador")
        self.novo(prestador)
        morador = self.conta("morador")

        def visiveis():
            chips = [c["id"] for c in morador.get("/api/categorias").get_json()]
            lista = morador.get("/api/prestadores?categoria_id=1").get_json()["prestadores"]
            todos = morador.get("/api/prestadores").get_json()["prestadores"]
            return 1 in chips, len(lista), len(todos)

        self.assertEqual(visiveis(), (True, 1, 1))
        self.sql("UPDATE categorias SET ativa = 0 WHERE id = 1")
        self.assertEqual(visiveis(), (False, 0, 0))
        self.sql("UPDATE categorias SET ativa = 1 WHERE id = 1")
        self.assertEqual(visiveis(), (True, 1, 1))


class StatusTest(BaseTest):
    def setUp(self):
        super().setUp()
        self.prestador = self.conta("prestador")
        self.pid = self.novo(self.prestador).get_json()["id"]
        self.url = f"/api/prestadores/{self.pid}/status"

    def status(self):
        return self.prestador.get(f"/api/prestadores/{self.pid}").get_json()["status"]

    def test_toggle_status(self):
        self.assertEqual(self.prestador.patch(self.url).get_json()["status"], "disponivel")
        self.assertEqual(self.prestador.patch(self.url).get_json()["status"], "ocupado")

    def test_status_explicito_e_persistencia(self):
        self.prestador.patch(self.url, json={"status": "disponivel"})
        self.assertEqual(self.status(), "disponivel")

    def test_status_invalido(self):
        for s in ("verde", "", 1, []):
            self.assertEqual(self.prestador.patch(self.url, json={"status": s}).status_code, 400, s)

    def test_json_malformado_nao_alterna(self):
        r = self.prestador.patch(self.url, data="{", content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.status(), "ocupado")

    def test_so_o_dono_altera(self):
        outro = self.conta("prestador", "outro@exemplo.com")
        self.novo(outro)
        sem_perfil = self.conta("prestador", "novo@exemplo.com")
        self.assertEqual(self.client.patch(self.url).status_code, 401)
        for c in (outro, sem_perfil, self.conta("morador")):
            self.assertEqual(c.patch(self.url).status_code, 403)
        self.assertEqual(self.status(), "ocupado")

    def test_prestador_inexistente(self):
        for pid in (999, 2**70):
            r = self.prestador.patch(f"/api/prestadores/{pid}/status")
            self.assertEqual(r.status_code, 404)
            self.assertIn("erro", r.get_json())


class ListagemTest(BaseTest):
    def setUp(self):
        super().setUp()
        for nome, cat, disponivel in (
            ("Ana", 1, False), ("Zeca", 1, True), ("Bia", 1, True), ("Davi", 2, False),
        ):
            c = self.conta("prestador", f"{nome.lower()}@exemplo.com")
            pid = self.novo(c, nome=nome, categoria_id=cat).get_json()["id"]
            if disponivel:
                c.patch(f"/api/prestadores/{pid}/status", json={"status": "disponivel"})
        self.morador = self.conta("morador")

    def listar(self, query=""):
        r = self.morador.get("/api/prestadores" + query)
        self.assertEqual(r.status_code, 200, r.get_json())
        d = r.get_json()
        return [p["nome"] for p in d["prestadores"]], d["ocultados"]

    def test_exige_login(self):
        self.assertEqual(self.client.get("/api/prestadores").status_code, 401)

    def test_disponiveis_primeiro(self):
        self.assertEqual(self.listar(), (["Bia", "Zeca", "Ana", "Davi"], 0))

    def test_filtro_por_categoria(self):
        self.assertEqual(self.listar("?categoria_id=1"), (["Bia", "Zeca", "Ana"], 0))
        self.assertEqual(self.listar("?categoria_id=3"), ([], 0))

    def test_apenas_disponiveis_conta_ocultados(self):
        self.assertEqual(self.listar("?apenas_disponiveis=true"), (["Bia", "Zeca"], 2))
        self.assertEqual(self.listar("?apenas_disponiveis=1&categoria_id=1"), (["Bia", "Zeca"], 1))
        self.assertEqual(self.listar("?apenas_disponiveis=1&categoria_id=2"), ([], 1))
        self.assertEqual(self.listar("?apenas_disponiveis=false")[1], 0)

    def test_card_traz_servico_e_oficio(self):
        p = self.morador.get("/api/prestadores?categoria_id=1").get_json()["prestadores"][0]
        self.assertEqual((p["categoria"], p["oficio"]), ("Elétrica", "Eletricista"))

    def test_nao_expoe_telefone(self):
        p = self.morador.get("/api/prestadores").get_json()["prestadores"][0]
        self.assertNotIn("telefone", p)
        self.assertNotIn("descricao", p)
        self.assertNotIn("usuario_id", p)

    def test_parametros_invalidos(self):
        for q in ("categoria_id=abc", "categoria_id=", "categoria_id=-1", "categoria_id=999",
                  "categoria_id=9999999999999999999", "apenas_disponiveis=sim"):
            self.assertEqual(self.morador.get("/api/prestadores?" + q).status_code, 400, q)


class AvaliacoesTest(BaseTest):
    def setUp(self):
        super().setUp()
        self.prestador = self.conta("prestador")
        self.pid = self.novo(self.prestador).get_json()["id"]
        self.url = f"/api/prestadores/{self.pid}/avaliacoes"
        self.morador = self.morador_com_nome("ana@exemplo.com", "Ana Lima")

    def morador_com_nome(self, email, nome):
        c = self.app.test_client()
        r = c.post("/api/usuarios", json={"email": email, "senha": SENHA, "papel": "morador",
                                          "nome": nome, "telefone": "31998765432"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.login(c, email).status_code, 200)
        return c

    def avaliar(self, cliente=None, **kw):
        return (cliente or self.morador).post(self.url, json={"nota": 5, **kw})

    def test_sem_avaliacoes(self):
        d = self.morador.get(self.url).get_json()
        self.assertEqual((d["nota_media"], d["total"], d["avaliacoes"], d["pode_avaliar"]),
                         (None, 0, [], True))
        p = self.morador.get("/api/prestadores").get_json()["prestadores"][0]
        self.assertEqual((p["nota_media"], p["total_avaliacoes"]), (None, 0))

    def test_media_aparece_no_detalhe_e_na_lista(self):
        self.assertEqual(self.avaliar(nota=5, comentario="  Rápido!\r\nRecomendo  ").status_code, 201)
        outro = self.morador_com_nome("bia@exemplo.com", "Bia")
        self.avaliar(outro, nota=4)
        terceiro = self.morador_com_nome("caio@exemplo.com", "Caio")
        self.avaliar(terceiro, nota=4)
        p = self.morador.get(f"/api/prestadores/{self.pid}").get_json()
        self.assertEqual((p["nota_media"], p["total_avaliacoes"]), (4.3, 3))
        p = self.morador.get("/api/prestadores").get_json()["prestadores"][0]
        self.assertEqual((p["nota_media"], p["total_avaliacoes"]), (4.3, 3))
        d = self.morador.get(self.url).get_json()
        self.assertEqual([a["autor"] for a in d["avaliacoes"]], ["Caio", "Bia", "Ana"])
        self.assertEqual(d["avaliacoes"][-1]["comentario"], "Rápido!\nRecomendo")

    def test_nota_e_comentario_invalidos(self):
        for nota in (0, 6, "5", 3.5, True, None, []):
            self.assertEqual(self.avaliar(nota=nota).status_code, 400, nota)
        self.assertEqual(self.avaliar(comentario="x" * 301).status_code, 400)
        self.assertEqual(self.avaliar(comentario=5).status_code, 400)
        self.assertEqual(self.avaliar(comentario="x" * 300).status_code, 201)

    def test_so_morador_avalia(self):
        self.assertEqual(self.avaliar(self.client).status_code, 401)
        self.assertEqual(self.avaliar(self.prestador).status_code, 403)
        self.assertFalse(self.prestador.get(self.url).get_json()["pode_avaliar"])
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_prestador_inexistente(self):
        self.assertEqual(self.morador.post("/api/prestadores/999/avaliacoes",
                                           json={"nota": 5}).status_code, 404)
        self.assertEqual(self.morador.get("/api/prestadores/999/avaliacoes").status_code, 404)

    def test_uma_por_atendimento_com_24h_de_intervalo(self):
        self.assertEqual(self.avaliar().status_code, 201)
        self.assertFalse(self.morador.get(self.url).get_json()["pode_avaliar"])
        self.assertEqual(self.avaliar(nota=1).status_code, 409)
        # Outro morador pode avaliar o mesmo prestador.
        self.assertEqual(self.avaliar(self.morador_com_nome("bia@exemplo.com", "Bia")).status_code, 201)
        # Passadas 24 h, a Ana avalia um novo atendimento.
        self.sql("""UPDATE avaliacoes SET criado_em =
                    strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-25 hours')""")
        self.assertTrue(self.morador.get(self.url).get_json()["pode_avaliar"])
        self.assertEqual(self.avaliar(nota=3).status_code, 201)
        self.assertEqual(self.morador.get(self.url).get_json()["total"], 3)

    def test_mostra_so_as_mais_recentes(self):
        for i in range(db.AVALIACOES_POR_PAGINA + 2):
            self.sql(f"""INSERT INTO avaliacoes (prestador_id, usuario_id, nota, criado_em)
                         VALUES ({self.pid}, 1, 4, '2026-01-{i + 1:02d}T00:00:00.000Z')""")
        d = self.morador.get(self.url).get_json()
        self.assertEqual(d["total"], db.AVALIACOES_POR_PAGINA + 2)
        self.assertEqual(len(d["avaliacoes"]), db.AVALIACOES_POR_PAGINA)
        self.assertEqual(d["avaliacoes"][0]["criado_em"][:10], f"2026-01-{db.AVALIACOES_POR_PAGINA + 2:02d}")

    def test_autor_sem_nome_aparece_como_morador(self):
        morador = self.conta("morador")  # conta antiga, sem nome
        self.avaliar(morador)
        self.assertEqual(self.morador.get(self.url).get_json()["avaliacoes"][0]["autor"], "Morador")


class MigracaoTest(unittest.TestCase):
    def test_usuarios_antigos_ganham_nome_e_telefone(self):
        conn = db.conectar(":memory:")
        self.addCleanup(conn.close)
        conn.executescript(
            """CREATE TABLE usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT,
                   email TEXT NOT NULL UNIQUE, senha_hash TEXT NOT NULL, papel TEXT NOT NULL);
               INSERT INTO usuarios (email, senha_hash, papel) VALUES ('a@b.c', 'x', 'morador');"""
        )
        db.init_db(conn)
        db.init_db(conn)
        antigo = db.buscar_usuario(conn, 1)
        self.assertEqual((antigo["nome"], antigo["telefone"]), (None, None))
        u = db.criar_conta(conn, "n@exemplo.com", SENHA, "morador", "31998765432", "Ana")
        self.assertEqual((u["nome"], u["telefone"]), ("Ana", "31998765432"))
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("UPDATE usuarios SET telefone = '31899998888'")

    def test_banco_antigo_e_atualizado_sem_perder_dados(self):
        conn = db.conectar(":memory:")
        self.addCleanup(conn.close)
        conn.executescript(
            """CREATE TABLE categorias (id INTEGER PRIMARY KEY AUTOINCREMENT,
                   nome TEXT NOT NULL UNIQUE, icone TEXT, ativa INTEGER NOT NULL DEFAULT 1);
               CREATE TABLE prestadores (id INTEGER PRIMARY KEY AUTOINCREMENT,
                   nome TEXT NOT NULL, telefone TEXT NOT NULL,
                   categoria_id INTEGER NOT NULL REFERENCES categorias(id),
                   status TEXT NOT NULL DEFAULT 'ocupado', atualizado_em TEXT);
               INSERT INTO categorias (nome, icone, ativa) VALUES ('Encanador', '🚰', 1),
                   ('Eletricista', '💡', 1), ('Chaveiro', '🔑', 1), ('Frete', '🚚', 0),
                   ('Gás', '🔥', 1), ('Pedreiro', NULL, 1);
               INSERT INTO prestadores (nome, telefone, categoria_id)
                   VALUES ('Antigo', '31999998888', 1);"""
        )
        db.init_db(conn)
        db.init_db(conn)  # pode rodar de novo sem erro
        antigo = db.buscar_prestador(conn, 1)
        self.assertEqual(
            (antigo["nome"], antigo["categoria_id"], antigo["categoria"], antigo["oficio"],
             antigo["descricao"]),
            ("Antigo", 1, "Encanamento", "Encanador", ""),
        )
        self.assertEqual(
            [(c["nome"], c["oficio"], c["icone"], c["ativa"])
             for c in db.listar_categorias(conn, apenas_ativas=False)],
            [("Elétrica", "Eletricista", "⚡", 1), ("Encanamento", "Encanador", "🔧", 1),
             ("Gás", "Entregador de gás", "🔥", 1), ("Chaveiro", "Chaveiro", "🔑", 1),
             ("Frete", "Frete", "🚚", 0), ("Faxina", "Faxina", "🧹", 0),
             ("Pedreiro", "Pedreiro", None, 1)],
        )
        u = db.criar_usuario(conn, "a@exemplo.com", SENHA, "prestador")
        db.criar_prestador(conn, "Novo", "31999998888", 1, u["id"])
        self.assertEqual(len(db.listar_prestadores(conn)["prestadores"]), 2)


if __name__ == "__main__":
    unittest.main()
