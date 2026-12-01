import sqlite3
import os
from flask import g
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "apoio.db")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


def close_db(error=None):
    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")

    db.executescript("""
        CREATE TABLE IF NOT EXISTS sessoes (
            id TEXT PRIMARY KEY,
            papel TEXT NOT NULL,
            status TEXT NOT NULL,
            conversa_id TEXT,
            ultima_atividade TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS conversas (
            id TEXT PRIMARY KEY,
            estudante_id TEXT NOT NULL,
            ouvinte_id TEXT NOT NULL,
            criada_em TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mensagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversa_id TEXT NOT NULL,
            remetente_id TEXT NOT NULL,
            conteudo TEXT NOT NULL,
            data_criacao TEXT NOT NULL,

            FOREIGN KEY (conversa_id)
                REFERENCES conversas(id)
                ON DELETE CASCADE
        );
    """)

    db.commit()
    db.close()


def limpar_sessoes_expiradas():

    db = get_db()

    limite = (
        datetime.now(timezone.utc)
        - timedelta(minutes=30)
    ).isoformat()

    expiradas = db.execute("""
        SELECT id, conversa_id
        FROM sessoes
        WHERE ultima_atividade < ?
    """, (limite,)).fetchall()

    for sessao in expiradas:

        conversa_id = sessao["conversa_id"]

        if conversa_id:

            conversa = db.execute("""
                SELECT estudante_id, ouvinte_id
                FROM conversas
                WHERE id = ?
            """, (conversa_id,)).fetchone()

            if conversa:

                participante = (
                    conversa["estudante_id"]
                    if conversa["ouvinte_id"] == sessao["id"]
                    else conversa["ouvinte_id"]
                )

                db.execute("""
                    UPDATE sessoes
                    SET status = 'encerrada',
                        conversa_id = NULL
                    WHERE id = ?
                """, (participante,))

                db.execute("""
                    DELETE FROM conversas
                    WHERE id = ?
                """, (conversa_id,))

        db.execute(
            "DELETE FROM sessoes WHERE id = ?",
            (sessao["id"],)
        )

    db.commit()


def atualizar_sessao(usuario_id):

    db = get_db()

    agora = datetime.now(timezone.utc).isoformat()

    db.execute("""
        UPDATE sessoes
        SET ultima_atividade = ?
        WHERE id = ?
    """, (agora, usuario_id))

    db.commit()


def encontrar_par(usuario_id, papel):

    db = get_db()

    outro_papel = (
        "ouvinte" if papel == "estudante"
        else "estudante"
    )

    # Procurar alguém que esteja esperando
    parceiro = db.execute("""
        SELECT id FROM sessoes
        WHERE papel = ?
        AND status = 'aguardando'
        AND id != ?
        ORDER BY ultima_atividade ASC
        LIMIT 1
    """, (outro_papel, usuario_id)).fetchone()

    if not parceiro:
        return None

    parceiro_id = parceiro["id"]

    conversa_id = __import__("uuid").uuid4().hex

    agora = datetime.now(timezone.utc).isoformat()

    estudante_id = (
        usuario_id if papel == "estudante"
        else parceiro_id
    )

    ouvinte_id = (
        usuario_id if papel == "ouvinte"
        else parceiro_id
    )

    db.execute("""
        INSERT INTO conversas
        (id, estudante_id, ouvinte_id, criada_em)
        VALUES (?, ?, ?, ?)
    """, (
        conversa_id,
        estudante_id,
        ouvinte_id,
        agora
    ))

    db.execute("""
        UPDATE sessoes
        SET status = 'pareado',
            conversa_id = ?
        WHERE id = ?
        AND status = 'aguardando'
    """, (conversa_id, parceiro_id))

    db.execute("""
        UPDATE sessoes
        SET status = 'pareado',
            conversa_id = ?
        WHERE id = ?
    """, (conversa_id, usuario_id))

    db.commit()

    return conversa_id


def excluir_conversa(usuario_id):

    db = get_db()

    usuario = db.execute("""
        SELECT conversa_id
        FROM sessoes
        WHERE id = ?
    """, (usuario_id,)).fetchone()

    if not usuario:
        return

    conversa_id = usuario["conversa_id"]

    if conversa_id:

        conversa = db.execute("""
            SELECT estudante_id, ouvinte_id
            FROM conversas
            WHERE id = ?
        """, (conversa_id,)).fetchone()

        if conversa:

            outro_usuario = (
                conversa["estudante_id"]
                if conversa["ouvinte_id"] == usuario_id
                else conversa["ouvinte_id"]
            )

            db.execute("""
                UPDATE sessoes
                SET status = 'encerrada',
                    conversa_id = NULL
                WHERE id = ?
            """, (outro_usuario,))

            # Ao excluir a conversa, as mensagens
            # também são removidas automaticamente.
            db.execute("""
                DELETE FROM conversas
                WHERE id = ?
            """, (conversa_id,))

    db.execute("""
        DELETE FROM sessoes
        WHERE id = ?
    """, (usuario_id,))

    db.commit()