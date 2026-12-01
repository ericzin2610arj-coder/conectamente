from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    g
)

import uuid
import os

from database import (
    get_db,
    close_db,
    init_db,
    limpar_sessoes_expiradas,
    atualizar_sessao,
    encontrar_par,
    excluir_conversa
)

from moderation import verificar_mensagem


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "chave-de-desenvolvimento-conectamente"
)

app.teardown_appcontext(close_db)


# Inicialização do banco
with app.app_context():
    init_db()


# Identificação anônima
@app.before_request
def iniciar_sessao():

    if request.endpoint == "static":
        return

    limpar_sessoes_expiradas()

    if "usuario_id" not in session:
        session["usuario_id"] = str(uuid.uuid4())

    atualizar_sessao(session["usuario_id"])


# Página inicial
@app.route("/")
def inicio():

    db = get_db()

    usuario = db.execute("""
        SELECT * FROM sessoes
        WHERE id = ?
    """, (session["usuario_id"],)).fetchone()

    if usuario:

        if usuario["status"] == "aguardando":
            return redirect(url_for("aguardando"))

        if usuario["status"] == "pareado":
            return redirect(url_for("chat"))

        if usuario["status"] == "encerrada":
            return render_template("encerrada.html")

    return render_template("index.html")


# Escolher função e entrar na fila
@app.route("/entrar", methods=["POST"])
def entrar():

    papel = request.form.get("papel")

    if papel not in ["estudante", "ouvinte"]:
        flash("Selecione uma função válida.", "erro")
        return redirect(url_for("inicio"))

    db = get_db()

    usuario_id = session["usuario_id"]

    agora = __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc
    ).isoformat()

    # Registrar o participante
    db.execute("""
        INSERT INTO sessoes
        (id, papel, status, conversa_id, ultima_atividade)
        VALUES (?, ?, 'aguardando', NULL, ?)

        ON CONFLICT(id)
        DO UPDATE SET
            papel = excluded.papel,
            status = 'aguardando',
            conversa_id = NULL,
            ultima_atividade = excluded.ultima_atividade
    """, (usuario_id, papel, agora))

    db.commit()

    # Procurar um participante disponível
    encontrar_par(usuario_id, papel)

    return redirect(url_for("aguardando"))


# Fila de espera
@app.route("/aguardando")
def aguardando():

    db = get_db()

    usuario = db.execute("""
        SELECT status, papel
        FROM sessoes
        WHERE id = ?
    """, (session["usuario_id"],)).fetchone()

    if not usuario:
        return redirect(url_for("inicio"))

    if usuario["status"] == "pareado":
        return redirect(url_for("chat"))

    if usuario["status"] == "encerrada":
        return render_template("encerrada.html")

    if usuario["status"] != "aguardando":
        return redirect(url_for("inicio"))

    return render_template(
        "aguardando.html",
        papel=usuario["papel"]
    )


# Conversa privada
@app.route("/chat")
def chat():

    db = get_db()

    usuario_id = session["usuario_id"]

    usuario = db.execute("""
        SELECT * FROM sessoes
        WHERE id = ?
    """, (usuario_id,)).fetchone()

    if not usuario:
        return redirect(url_for("inicio"))

    if usuario["status"] == "encerrada":
        return render_template("encerrada.html")

    if usuario["status"] != "pareado":
        return redirect(url_for("aguardando"))

    conversa_id = usuario["conversa_id"]

    conversa = db.execute("""
        SELECT * FROM conversas
        WHERE id = ?
    """, (conversa_id,)).fetchone()

    if not conversa:
        return redirect(url_for("inicio"))

    # Conferir se o participante pertence à conversa
    if usuario_id not in (
        conversa["estudante_id"],
        conversa["ouvinte_id"]
    ):
        return redirect(url_for("inicio"))

    mensagens = db.execute("""
        SELECT * FROM mensagens
        WHERE conversa_id = ?
        ORDER BY id ASC
    """, (conversa_id,)).fetchall()

    return render_template(
        "chat.html",
        mensagens=mensagens,
        usuario_id=usuario_id,
        papel=usuario["papel"]
    )


# Enviar mensagem
@app.route("/enviar", methods=["POST"])
def enviar():

    mensagem = request.form.get(
        "mensagem", ""
    ).strip()

    if not mensagem:
        flash("Digite uma mensagem.", "erro")
        return redirect(url_for("chat"))

    if len(mensagem) > 1000:
        flash("A mensagem ultrapassa 1000 caracteres.", "erro")
        return redirect(url_for("chat"))

    db = get_db()

    usuario_id = session["usuario_id"]

    usuario = db.execute("""
        SELECT * FROM sessoes
        WHERE id = ?
        AND status = 'pareado'
    """, (usuario_id,)).fetchone()

    if not usuario:
        return redirect(url_for("inicio"))

    conversa_id = usuario["conversa_id"]

    resultado = verificar_mensagem(mensagem)

    if resultado == "abuso":

        flash(
            "Mensagem bloqueada: identificamos termos ofensivos. "
            "Mantenha o respeito durante a conversa.",
            "erro"
        )

        return redirect(url_for("chat"))

    if resultado == "risco":

        flash(
            "Percebemos que você pode estar passando por um momento "
            "difícil. O CVV oferece apoio emocional gratuito pelo "
            "telefone 188, 24 horas por dia, ou pelo chat em cvv.org.br. "
            "Procure também alguém de confiança ou um profissional. "
            "Em perigo imediato, procure um serviço de emergência.",
            "risco"
        )

        return redirect(url_for("chat"))

    # Confirmar que a conversa ainda existe
    conversa = db.execute("""
        SELECT id FROM conversas
        WHERE id = ?
    """, (conversa_id,)).fetchone()

    if not conversa:
        return redirect(url_for("inicio"))

    db.execute("""
        INSERT INTO mensagens
        (conversa_id, remetente_id, conteudo, data_criacao)
        VALUES (?, ?, ?, datetime('now'))
    """, (
        conversa_id,
        usuario_id,
        mensagem
    ))

    db.commit()

    return redirect(url_for("chat"))


# Encerrar atendimento
@app.route("/encerrar", methods=["POST"])
def encerrar():

    usuario_id = session["usuario_id"]

    excluir_conversa(usuario_id)

    session.clear()

    flash(
        "Atendimento encerrado. O histórico da conversa foi apagado.",
        "sucesso"
    )

    return redirect(url_for("inicio"))


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )