from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from fastapi.staticfiles import StaticFiles
import sqlite3
import os
import random
import hashlib
import hmac
import secrets
import requests
from dotenv import load_dotenv


load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "obrabot.db")

app = FastAPI(title="OBRA-BOT API", version="5.0.0")

app.mount("/assets", StaticFiles(directory=os.path.join(BASE_DIR, "assets")), name="assets")

# Permitir CORS para acesso via Live Server (5500) ou diretamente pelo FastAPI (8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# BANCO DE DADOS SQLITE
# ==============================================================================
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS empresas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_empresa TEXT NOT NULL,
            cnpj TEXT,
            email TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL,
            codigo_empresa TEXT UNIQUE NOT NULL,
            criado_em TEXT NOT NULL
        );
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cargo TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL,
            empresa_id INTEGER NOT NULL,
            criado_em TEXT NOT NULL,
            FOREIGN KEY (empresa_id) REFERENCES empresas(id) ON DELETE CASCADE
        );
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS relatorios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_id INTEGER NOT NULL,
            funcionario_id INTEGER NOT NULL,
            obra_local TEXT NOT NULL,
            mensagem_bruta TEXT NOT NULL,
            mensagem_formal TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pendente',
            criado_em TEXT NOT NULL,
            FOREIGN KEY (empresa_id) REFERENCES empresas(id) ON DELETE CASCADE,
            FOREIGN KEY (funcionario_id) REFERENCES funcionarios(id) ON DELETE CASCADE
        );
    """)

    conn.commit()
    conn.close()


@app.on_event("startup")
def on_startup():
    init_db()


# ==============================================================================
# SEGURANÇA DE SENHA E GERAÇÃO DE CÓDIGO DE 6 DÍGITOS
# ==============================================================================
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def gerar_codigo_empresa(conn: sqlite3.Connection) -> str:
    while True:
        codigo = f"{random.randint(100000, 999999)}"
        existe = conn.execute(
            "SELECT id FROM empresas WHERE codigo_empresa = ?", (codigo,)
        ).fetchone()
        if not existe:
            return codigo


# ==============================================================================
# SCHEMAS PYDANTIC
# ==============================================================================
class CadastroEmpresaSchema(BaseModel):
    nome_empresa: str = Field(..., min_length=2)
    cnpj: Optional[str] = ""
    email: str = Field(..., min_length=5)
    senha: str = Field(..., min_length=4)


class CadastroFuncionarioSchema(BaseModel):
    nome: str = Field(..., min_length=2)
    cargo: str = Field(..., min_length=2)
    codigo_empresa: str = Field(..., min_length=6, max_length=6)
    email: str = Field(..., min_length=5)
    senha: str = Field(..., min_length=4)


class LoginSchema(BaseModel):
    perfil: str  # "empresa" ou "funcionario"
    email: str
    senha: str


class MensagemSchema(BaseModel):
    funcionario_id: int
    empresa_id: int
    obra_local: Optional[str] = "Canteiro Principal"
    mensagem_bruta: str = Field(..., min_length=2)


class AtualizarStatusSchema(BaseModel):
    status: str


# ==============================================================================
# ROTAS HTML: LOGIN ÚNICO + 2 TELAS INDEPENDENTES (OPERÁRIO E EMPRESA)
# ==============================================================================
@app.get("/")
@app.get("/index.html")
def serve_login_page():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/operario")
@app.get("/operario.html")
def serve_operario_page():
    return FileResponse(os.path.join(BASE_DIR, "operario.html"))


@app.get("/empresa")
@app.get("/empresa.html")
def serve_empresa_page():
    return FileResponse(os.path.join(BASE_DIR, "empresa.html"))


@app.get("/style.css")
def serve_stylesheet():
    return FileResponse(os.path.join(BASE_DIR, "style.css"), media_type="text/css")


@app.get("/api/health")
def health_check():
    return {"status": "ok", "database": "sqlite", "timestamp": datetime.now().isoformat()}


# ==============================================================================
# ROTAS DE AUTENTICAÇÃO E CADASTRO
# ==============================================================================
@app.post("/api/cadastro/empresa")
def cadastrar_empresa(payload: CadastroEmpresaSchema):
    conn = get_db()
    try:
        email_norm = payload.email.strip().lower()
        ja_existe = conn.execute("SELECT id FROM empresas WHERE email = ?", (email_norm,)).fetchone()
        if ja_existe:
            raise HTTPException(status_code=400, detail="Este e-mail corporativo já está cadastrado.")

        codigo = gerar_codigo_empresa(conn)
        senha_hash = hash_password(payload.senha)
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")

        cursor = conn.execute(
            """
            INSERT INTO empresas (nome_empresa, cnpj, email, senha_hash, codigo_empresa, criado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (payload.nome_empresa.strip(), (payload.cnpj or "").strip(), email_norm, senha_hash, codigo, agora),
        )
        conn.commit()
        empresa_id = cursor.lastrowid

        return {
            "mensagem": "Empresa cadastrada com sucesso!",
            "usuario": {
                "id": empresa_id,
                "perfil": "empresa",
                "nome": payload.nome_empresa.strip(),
                "email": email_norm,
                "empresa_id": empresa_id,
                "nome_empresa": payload.nome_empresa.strip(),
                "codigo_empresa": codigo,
                "cargo": "Engenharia / Diretoria",
            },
        }
    finally:
        conn.close()


@app.post("/api/cadastro/funcionario")
def cadastrar_funcionario(payload: CadastroFuncionarioSchema):
    conn = get_db()
    try:
        email_norm = payload.email.strip().lower()
        codigo_limpo = payload.codigo_empresa.strip()

        empresa = conn.execute(
            "SELECT id, nome_empresa, codigo_empresa FROM empresas WHERE codigo_empresa = ?",
            (codigo_limpo,),
        ).fetchone()
        if not empresa:
            raise HTTPException(
                status_code=404,
                detail="Código de empresa inválido. Verifique os 6 dígitos com a Engenharia.",
            )

        ja_existe = conn.execute(
            "SELECT id FROM funcionarios WHERE email = ?", (email_norm,)
        ).fetchone()
        if ja_existe:
            raise HTTPException(status_code=400, detail="Este e-mail já está cadastrado como operário.")

        senha_hash = hash_password(payload.senha)
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")

        cursor = conn.execute(
            """
            INSERT INTO funcionarios (nome, cargo, email, senha_hash, empresa_id, criado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (payload.nome.strip(), payload.cargo.strip(), email_norm, senha_hash, empresa["id"], agora),
        )
        conn.commit()
        func_id = cursor.lastrowid

        return {
            "mensagem": "Operário vinculado à empresa com sucesso!",
            "usuario": {
                "id": func_id,
                "perfil": "funcionario",
                "nome": payload.nome.strip(),
                "email": email_norm,
                "empresa_id": empresa["id"],
                "nome_empresa": empresa["nome_empresa"],
                "codigo_empresa": empresa["codigo_empresa"],
                "cargo": payload.cargo.strip(),
            },
        }
    finally:
        conn.close()


@app.post("/api/login")
def login(payload: LoginSchema):
    conn = get_db()
    try:
        email_norm = payload.email.strip().lower()
        perfil = payload.perfil.strip().lower()

        if perfil == "empresa":
            empresa = conn.execute(
                "SELECT * FROM empresas WHERE email = ?", (email_norm,)
            ).fetchone()
            if not empresa or not verify_password(payload.senha, empresa["senha_hash"]):
                raise HTTPException(status_code=401, detail="E-mail ou senha da empresa incorretos.")

            return {
                "mensagem": "Login realizado com sucesso!",
                "usuario": {
                    "id": empresa["id"],
                    "perfil": "empresa",
                    "nome": empresa["nome_empresa"],
                    "email": empresa["email"],
                    "empresa_id": empresa["id"],
                    "nome_empresa": empresa["nome_empresa"],
                    "codigo_empresa": empresa["codigo_empresa"],
                    "cargo": "Engenharia / Diretoria",
                },
            }

        elif perfil == "funcionario":
            func = conn.execute(
                """
                SELECT f.*, e.nome_empresa, e.codigo_empresa
                FROM funcionarios f
                JOIN empresas e ON f.empresa_id = e.id
                WHERE f.email = ?
                """,
                (email_norm,),
            ).fetchone()
            if not func or not verify_password(payload.senha, func["senha_hash"]):
                raise HTTPException(status_code=401, detail="E-mail ou senha do operário incorretos.")

            return {
                "mensagem": "Login realizado com sucesso!",
                "usuario": {
                    "id": func["id"],
                    "perfil": "funcionario",
                    "nome": func["nome"],
                    "email": func["email"],
                    "empresa_id": func["empresa_id"],
                    "nome_empresa": func["nome_empresa"],
                    "codigo_empresa": func["codigo_empresa"],
                    "cargo": func["cargo"],
                },
            }

        else:
            raise HTTPException(status_code=400, detail="Perfil de acesso inválido.")
    finally:
        conn.close()


# ==============================================================================
# ROTA DE TRANSFORMAÇÃO VIA IA + SALVAMENTO NO BANCO
# ==============================================================================
@app.post("/api/transformar")
def transformar_mensagem(payload: MensagemSchema):
    conn = get_db()
    try:
        func = conn.execute(
            """
            SELECT f.id, f.nome, f.cargo, f.empresa_id, e.nome_empresa
            FROM funcionarios f
            JOIN empresas e ON f.empresa_id = e.id
            WHERE f.id = ? AND f.empresa_id = ?
            """,
            (payload.funcionario_id, payload.empresa_id),
        ).fetchone()

        if not func:
            raise HTTPException(
                status_code=404,
                detail="Funcionário não encontrado ou não vinculado a esta empresa.",
            )

        agora_str = datetime.now().strftime("%d/%m/%Y às %H:%M")
        obra_local = (payload.obra_local or "Canteiro Principal").strip()

        api_key = os.getenv("OPENROUTER_API_KEY")
        modelo = os.getenv("OPENROUTER_MODEL", "openrouter/auto")

        texto_formal = ""

        if api_key and api_key != "coloque_aqui_sua_chave_api":
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }

            system_prompt = (
                "Você é um assistente técnico de engenharia civil encarregado de padronizar "
                "comunicações de canteiro de obra. Sua tarefa é transformar o relato informal "
                "de um operário em um comunicado técnico, objetivo e claro para a diretoria.\n\n"
                "REGRAS:\n"
                "1. Utilize EXATAMENTE os metadados reais fornecidos abaixo (não invente nomes, datas ou obras).\n"
                "2. Mantenha a essência exata da solicitação ou problema relatado; não invente ocorrências.\n"
                "3. Traduza termos populares, gírias de obra e nomes informais de equipamentos/materiais para "
                "seus nomes técnicos formais na engenharia civil (ex: 'makita' -> 'serra mármore', "
                "'zarcão' -> 'fundo anticorrosivo', 'lixadeira' -> 'esmerilhadeira angular').\n"
                "4. Use linguagem direta, técnica e sem floreios.\n\n"
                "FORMATO DE SAÍDA OBRIGATÓRIO:\n"
                f"Data/Hora: {agora_str} | Obra/Frente: {obra_local}\n"
                f"Empresa: {func['nome_empresa']} | Relator: {func['nome']} ({func['cargo']})\n\n"
                "Ocorrência: [Reescreva o problema relatado em 1 parágrafo curto e técnico]\n"
                "Ação Requerida: [Deduza objetivamente a providência necessária da engenharia/suprimentos]"
            )

            body = {
                "model": modelo,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": payload.mensagem_bruta.strip()},
                ],
            }

            try:
                response = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=body,
                    timeout=30,
                )
                res_data = response.json()
                if "choices" in res_data and len(res_data["choices"]) > 0:
                    texto_formal = res_data["choices"][0]["message"]["content"].strip()
                else:
                    print("AVISO OPENROUTER:", res_data)
            except Exception as exc:
                print("ERRO DE REDE OPENROUTER:", exc)

        # Fallback automático caso a chave API não esteja configurada ou falhe
        if not texto_formal:
            texto_formal = (
                f"Data/Hora: {agora_str} | Obra/Frente: {obra_local}\n"
                f"Empresa: {func['nome_empresa']} | Relator: {func['nome']} ({func['cargo']})\n\n"
                f"Ocorrência: Registro técnico referente ao comunicado de campo: '{payload.mensagem_bruta.strip()}'.\n"
                "Ação Requerida: Avaliar demanda operacional/suprimentos e providenciar atendimento junto ao canteiro."
            )

        cursor = conn.execute(
            """
            INSERT INTO relatorios (
                empresa_id, funcionario_id, obra_local, mensagem_bruta, mensagem_formal, status, criado_em
            )
            VALUES (?, ?, ?, ?, ?, 'Pendente', ?)
            """,
            (
                func["empresa_id"],
                func["id"],
                obra_local,
                payload.mensagem_bruta.strip(),
                texto_formal,
                agora_str,
            ),
        )
        conn.commit()
        relatorio_id = cursor.lastrowid

        return {
            "id": relatorio_id,
            "obra_local": obra_local,
            "mensagem_bruta": payload.mensagem_bruta.strip(),
            "mensagem_formal": texto_formal,
            "status": "Pendente",
            "criado_em": agora_str,
            "relator_nome": func["nome"],
            "relator_cargo": func["cargo"],
        }
    finally:
        conn.close()


# ==============================================================================
# ROTAS DE CONSULTA E GESTÃO DE RELATÓRIOS
# ==============================================================================
@app.get("/api/relatorios/{empresa_id}")
def listar_relatorios_empresa(empresa_id: int):
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT r.id, r.obra_local, r.mensagem_bruta, r.mensagem_formal, r.status, r.criado_em,
                   f.nome AS relator_nome, f.cargo AS relator_cargo
            FROM relatorios r
            JOIN funcionarios f ON r.funcionario_id = f.id
            WHERE r.empresa_id = ?
            ORDER BY r.id DESC
            """,
            (empresa_id,),
        ).fetchall()

        return {"relatorios": [dict(row) for row in rows]}
    finally:
        conn.close()


@app.get("/api/meus-relatorios/{funcionario_id}")
def listar_relatorios_funcionario(funcionario_id: int):
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT id, obra_local, mensagem_bruta, mensagem_formal, status, criado_em
            FROM relatorios
            WHERE funcionario_id = ?
            ORDER BY id DESC
            """,
            (funcionario_id,),
        ).fetchall()

        return {"relatorios": [dict(row) for row in rows]}
    finally:
        conn.close()


@app.patch("/api/relatorios/{relatorio_id}/status")
def atualizar_status_relatorio(relatorio_id: int, payload: AtualizarStatusSchema):
    status_validos = {"Pendente", "Em Análise", "Resolvido"}
    if payload.status not in status_validos:
        raise HTTPException(status_code=400, detail="Status inválido.")

    conn = get_db()
    try:
        cursor = conn.execute(
            "UPDATE relatorios SET status = ? WHERE id = ?",
            (payload.status, relatorio_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Relatório não encontrado.")
        return {"mensagem": "Status atualizado com sucesso.", "status": payload.status}
    finally:
        conn.close()


