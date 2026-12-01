import re
import unicodedata


PALAVRAS_PROIBIDAS = [
    "idiota",
    "imbecil",
    "inutil",
    "burro",
    "retardado",
    "desgracado",
    "otario",
    "babaca",
    "lixo humano",
    "vai se ferrar",
    "morre",
    "morra",
    "mata"
    "arrombado",
    "filho da puta",
    "fdp",
    "pau no cu",
    "pnc"
]


PALAVRAS_DE_RISCO = [
    "suicidio",
    "me matar",
    "quero morrer",
    "tirar minha vida",
    "acabar com minha vida",
    "nao quero mais viver",
    "me machucar",
    "me cortar",
    "quero me matar",
    "sou inutil",
    "nao sirvo pra nada"
]


def normalizar(texto):

    texto = texto.lower()

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        caractere
        for caractere in texto
        if unicodedata.category(caractere) != "Mn"
    )

    return texto


def verificar_mensagem(mensagem):

    texto = normalizar(mensagem)

    # Verificação de risco
    for palavra in PALAVRAS_DE_RISCO:

        if palavra in texto:
            return "risco"

    # Verificação de ofensas
    for palavra in PALAVRAS_PROIBIDAS:

        padrao = (
            r"(?<!\w)"
            + re.escape(palavra)
            + r"(?!\w)"
        )

        if re.search(padrao, texto):
            return "abuso"

    return "ok"