Markdown
# OBRA-BOT — Padronização Inteligente de Comunicados de Obra

Sistema web desenvolvido para conectar operários de campo e equipes de engenharia/diretoria, convertendo relatos informais do canteiro de obras em relatórios técnicos padronizados com o auxílio de Inteligência Artificial.

Projeto desenvolvido como Trabalho de Conclusão de Curso (TCC) no curso Técnico em Desenvolvimento de Sistemas / Informática para Internet — **SENAI**.

---

## Funcionalidades

- **Portal Único com Sessões Isoladas:** Tela inicial unificada (`index.html`) que autentica e redireciona cada perfil para sua respectiva interface (`operario.html` ou `empresa.html`), utilizando `sessionStorage` para permitir o uso simultâneo em abas separadas.
- **Vínculo por Código Corporativo:** Cada construtora recebe automaticamente um código exclusivo de **6 dígitos** para vincular seus operários no momento do cadastro.
- **Tradução Técnica via IA:** Integração com a API do **OpenRouter** para converter gírias e termos informais de canteiro em linguagem técnica de engenharia civil (com modo *fallback* estruturado caso a API esteja indisponível).
- **Painel Gerencial da Engenharia:** Visualização de indicadores (Total, Pendentes e Resolvidos), filtros por status, atualização em tempo real e comparação lado a lado entre o relato original e o documento técnico.
- **Histórico de Campo:** Acompanhamento pelo operário de todos os comunicados enviados e seus respectivos status (`Pendente`, `Em Análise` ou `Resolvido`).

---

## Tecnologias Utilizadas

- **Backend:** Python 3, FastAPI, Uvicorn, Pydantic
- **Banco de Dados:** SQLite3 (`obrabot.db` gerado automaticamente na inicialização)
- **Inteligência Artificial:** OpenRouter API (`requests` + `python-dotenv`)
- **Frontend:** HTML5, Tailwind CSS, CSS3 (`style.css`) e JavaScript Vanilla

---

## Estrutura do Projeto

```text
obrabot/
├── assets/               # Imagens de fundo das interfaces
├── .env-example          # Modelo de configuração das variáveis de ambiente
├── .gitignore            # Arquivos ignorados pelo Git
├── empresa.html          # Painel gerencial da Engenharia / Diretoria
├── index.html            # Tela única de Login e Cadastro
├── LICENSE               # Licença MIT
├── main.py               # API FastAPI, autenticação, SQLite e integração IA
├── operario.html         # Terminal de envio de relatos do Operário
├── README.md             # Documentação do projeto
├── requirements.txt      # Dependências Python
└── style.css             # Folha de estilos e tema visual