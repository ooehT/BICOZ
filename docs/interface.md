# Interface — Mapa das Telas

Este documento liga cada tela do Figma à rota, aos arquivos e às rotas da API que ela usa. O front é feito em HTML, CSS e JavaScript puros, servidos pelo Flask (`back/app.py`). Os arquivos de `front/` ficam disponíveis em `/static/...`.

## 1. Visão Geral

| Tela (Figma) | Nome | Rota | Perfil | Histórias | Arquivos |
|---|---|---|---|---|---|
| 00 | Login | `/` | Todos | — | `login.html`, `js/login.js`, `css/acesso.css` |
| — | Criar conta | `/criar-conta` | Morador e prestador | H02 | `criar-conta.html`, `js/criar-conta.js`, `css/acesso.css` |
| — | Esqueci minha senha | `/esqueci-senha` | Todos | — | `esqueci-senha.html`, `js/esqueci-senha.js`, `css/acesso.css` |
| 01 / 01B | Serviços disponíveis | `/servicos` | Morador (prestador também vê) | H03, H04, H07 | `servicos.html`, `js/servicos.js`, `css/servicos.css` |
| 02 | Detalhes, contato e avaliações | painel sobre `/servicos` | Morador (prestador também vê) | H05, H08 | `js/contato.js`, `js/avaliacoes.js`, `css/contato.css`, `css/avaliacoes.css` |
| 03A / 03B | Meu status | `/prestador` | Prestador | H01 | `painel-prestador.html`, `js/painel.js`, `css/painel.css` |
| 06 | Meu perfil | `/prestador/perfil` | Prestador | H01, H02, H08 | `perfil-prestador.html`, `js/perfil.js`, `css/perfil.css` |
| 04 / 04B | Editar perfil | `/prestador/perfil/editar` | Prestador | H02 | `editar-perfil.html`, `js/editar-perfil.js`, `css/editar.css` |

As telas "Criar conta" e "Esqueci minha senha" não têm desenho próprio no Figma. Elas seguem o visual da tela 00.

A tela 05 do Figma (gestão de categorias pelo admin, H06) **não foi implementada**: o grupo decidiu deixar o perfil de admin de fora por enquanto. As categorias são fixas: Elétrica, Encanamento, Gás, Chaveiro e Frete.

## 2. Navegação

Depois do login, cada perfil cai na sua tela inicial. Uma página de outro perfil redireciona para a tela inicial do usuário logado, e uma página interna sem login volta para `/`. A exceção é a lista de serviços (`/servicos`), que o prestador também pode abrir.

```mermaid
flowchart TD
    L["00 · Login /"] -->|morador| S["01/01B · Serviços /servicos"]
    L -->|prestador| P["03A/03B · Meu status /prestador"]
    L --> C["Criar conta /criar-conta"]
    L --> E["Esqueci minha senha /esqueci-senha"]
    C -->|conta criada| S
    C -->|conta criada| P
    S -->|toca num card| D["02 · Contato (painel)"]
    D -->|fecha| S
    P -->|Meu perfil| M["06 · Meu perfil /prestador/perfil"]
    M -->|Editar perfil| ED["04/04B · Editar /prestador/perfil/editar"]
    ED -->|Salvar ou Voltar| M
    M -->|Voltar| P
    P -->|Ver lista de serviços| S
    S -->|"← Meu status (só prestador)"| P
```

## 3. Tela a Tela

### 00 · Login — `/`
- E-mail, senha e seletor "Sou morador / Sou prestador".
- Se o perfil escolhido não for o da conta, a pessoa entra mesmo assim, e a tela seguinte mostra um aviso.
- API: `POST /api/login`.

### Criar conta — `/criar-conta`
- Pede nome, e-mail, telefone e senha. O ofício só aparece para prestador.
- A conta e o perfil do prestador nascem juntos. O prestador começa como "Ocupado".
- API: `GET /api/categorias`, `POST /api/usuarios` e, em seguida, `POST /api/login`.

### Esqueci minha senha — `/esqueci-senha`
- Orienta a pessoa a falar com a administração. Não há envio de e-mail: quem cuida do servidor troca a senha pelo comando `redefinir-senha` (seção 6).

### 01 / 01B · Serviços disponíveis — `/servicos`
- Chips de categoria (H04): tocar no chip ativo volta a mostrar todas.
- Interruptor "Apenas Disponíveis" (H07): esconde os ocupados e informa quantos ficaram ocultos.
- Os disponíveis aparecem primeiro; os ocupados vêm no fim, com o card acinzentado (H03).
- Cada card mostra a nota média e o total de avaliações, por exemplo "★ 4,9 (48 avaliações)" (H08).
- A lista é atualizada a cada 1,5 s (RNF02: menos de 2 s). Com a aba escondida, a página não consulta o servidor.
- O prestador também pode abrir a lista, pelo botão "Ver lista de serviços" da tela 03. Para ele, o topo mostra "← Meu status" e o próprio card aparece com "(você)".
- API: `GET /api/categorias`, `GET /api/prestadores?categoria_id=&apenas_disponiveis=`.

### 02 · Detalhes e contato — painel sobre `/servicos`
- Abre ao tocar num card. Mostra nome, ofício, status, telefone e descrição.
- **Chamar no WhatsApp** abre `wa.me` com uma mensagem pronta. **Ligar** abre o discador (`tel:`).
- O status no painel é atualizado a cada 1,5 s. Para fechar, toque no fundo escuro ou aperte Esc.
- **Avaliações (H08):** abaixo dos botões aparecem as 10 avaliações mais recentes, com estrelas, primeiro nome do autor, data e comentário. O morador toca em **★ Avaliar**, escolhe de 1 a 5 estrelas e pode escrever um comentário opcional de até 300 caracteres.
- Regra: uma avaliação por atendimento. O mesmo morador só avalia o mesmo prestador de novo depois de 24 horas. O prestador vê as avaliações, mas não avalia.
- API: `GET /api/prestadores/<id>`, `GET /api/prestadores/<id>/avaliacoes` (traz `pode_avaliar` para o usuário logado), `POST /api/prestadores/<id>/avaliacoes` com `{"nota": 1..5, "comentario": "..."}`.

### 03A / 03B · Meu status — `/prestador`
- O cartão grande é verde (disponível) ou vermelho (ocupado). O cartão inteiro é o botão: um toque troca o status (H01).
- Abaixo do cartão: **Ver lista de serviços** (abre `/servicos`) e **Meu perfil**.
- O botão envia o status desejado, não um "alternar". Assim, dois toques rápidos ou duas abas abertas não invertem o status.
- API: `GET /api/me`, `GET /api/prestadores/<id>`, `PATCH /api/prestadores/<id>/status` com `{"status": "disponivel" | "ocupado"}`.

### 06 · Meu perfil — `/prestador/perfil`
- Mostra o perfil como os moradores o veem: ofício, telefone, avaliação média e descrição.
- Abaixo, as avaliações recentes que o prestador recebeu.
- API: `GET /api/me`, `GET /api/prestadores/<id>`, `GET /api/prestadores/<id>/avaliacoes`.

### 04 / 04B · Editar perfil — `/prestador/perfil/editar`
- O formulário abre preenchido com nome, telefone, ofício e descrição (até 500 caracteres).
- O erro do telefone (04B) aparece ao sair do campo. A regra é a mesma do back: 11 dígitos, com 9 depois do DDD.
- Se a categoria do prestador estiver desativada no banco, ela continua na lista para ele poder mantê-la.
- O status não muda aqui.
- API: `GET /api/categorias`, `GET /api/prestadores/<id>`, `PUT /api/prestadores/<id>`.

## 4. Diferenças em Relação ao Figma

| Onde | Figma | Implementado | Motivo |
|---|---|---|---|
| 02 | Só a nota | Nota, lista de avaliações e formulário "Avaliar" | O Figma não tem tela para avaliar; tudo fica no painel de contato |
| 06 | Só a nota | Nota e avaliações recentes | O prestador vê o que dizem dele |
| 02 | — | Aviso "Ocupado agora: pode demorar a responder." | O morador pode chamar mesmo assim, mas fica avisado |
| 03 | Sem botão de sair | Link **Sair** no topo | O prestador não tinha como sair |
| 06, 04 | Sem botão de voltar | **← Voltar** no topo | Navegação no celular |
| 04 | Título "Crie seu perfil" | "Editar perfil" | O perfil nasce junto com a conta; a tela só edita |
| 04B | Botão "Salvar" cinza enquanto há erro | Botão azul; tocar nele leva ao campo com erro | O erro fica visível ao lado do campo |
| 05 | Gestão de categorias pelo admin | Não implementada | Perfil de admin fora do escopo por enquanto; categorias fixas |

## 5. Arquivos Compartilhados

| Arquivo | Função |
|---|---|
| `js/api.js` | Todas as chamadas ao back e a tela inicial de cada perfil (`INICIO`) |
| `js/sessao.js` | Confere o login e o perfil nas páginas internas; botão Sair |
| `js/formulario.js` | Validação, mensagens de erro e envio dos formulários |
| `js/telefone.js` | Máscara e validação do telefone (mesmas regras do back) |
| `js/prestador.js` | Avatar com iniciais, selo Disponível/Ocupado e texto da nota ("★ 4,9 (48 avaliações)") |
| `js/avaliacoes.js` | Lista de avaliações (telas 02 e 06) e formulário com estrelas (tela 02) |
| `css/avaliacoes.css` | Visual das avaliações e das estrelas |
| `css/tokens.css` | Cores, raios e medidas do Figma (seção 7) |
| `css/componentes.css` | Base, botões, campos, mensagens, card, painel que sobe e interruptor |

## 6. Como Rodar

```powershell
pip install -r requirements.txt
cd back
python -m flask --app app run        # abre em http://127.0.0.1:5000
python test_api.py                   # testes da API
```

Quem esquece a senha pede a troca a quem cuida do servidor, que roda dentro de `back/`:

```powershell
python -m flask --app app redefinir-senha pessoa@exemplo.com
```

Os dados ficam em `back/bicoz.db` (SQLite), que não vai para o Git. As categorias padrão são criadas na primeira execução.

## 7. Tokens de Design

Definidos em `front/css/tokens.css`. Nas folhas de estilo, use sempre as variáveis, nunca o valor direto.

| Variável | Valor | Uso |
|---|---|---|
| `--cor-disponivel` | `#16a34a` | Disponível, interruptor ligado |
| `--cor-ocupado` | `#dc2626` | Ocupado, erros de campo |
| `--cor-primaria` | `#1d4ed8` | Botões, links, chip ativo |
| `--cor-whatsapp` | `#25d366` | Botão do WhatsApp |
| `--cor-estrela` | `#f59e0b` | Estrelas das avaliações |
| `--cor-texto` | `#111827` | Texto principal |
| `--cor-texto-secundario` | `#6b7280` | Legendas e dicas |
| `--cor-texto-suave` | `#9ca3af` | Placeholders, botão desativado |
| `--cor-fundo` | `#f8fafc` | Fundo das telas |
| `--cor-superficie` | `#ffffff` | Cards, topos, campos |
| `--cor-borda` | `#e5e7eb` | Bordas e divisórias |
| `--cor-avatar-ocupado` | `#9ca3af` | Avatar de quem está ocupado |
| `--raio-card` / `--raio-input` / `--raio-botao` | `16px` / `12px` / `16px` | Cantos arredondados |
| `--altura-botao` | `56px` | Botões principais |
| `--fonte` | Inter | Fonte de todas as telas |
