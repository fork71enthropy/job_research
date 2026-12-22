import os
import re

import psycopg

from veille.config import DATABASE_URL
from veille.telegram.client import appeler

# Le bot lit les messages reçus depuis le dernier passage (Telegram les garde 24 h).
# « 42 » : l'offre 42 passe en postulé ; « ecarte 42 » : elle passe en écartée.
FORMAT_POSTULE = re.compile(r"#?(\d+)")
FORMAT_ECARTE = re.compile(r"[ée]carte\s+#?(\d+)", re.IGNORECASE)
LIBELLES = {"postule": "postulé", "ecartee": "écartée"}
AIDE = "Envoie le numéro d'une offre (ex. 42) pour la passer en postulé, ou « ecarte 42 » pour l'écarter."


def changer_statut(connexion, id_offre, statut):
    ligne = connexion.execute(
        "UPDATE offres SET statut = %s, date_statut = now() WHERE id = %s RETURNING intitule, entreprise",
        (statut, id_offre),
    ).fetchone()
    connexion.commit()
    if ligne is None:
        return f"❓ Aucune offre #{id_offre} en base. {AIDE}"
    intitule, entreprise = ligne
    return f"✅ #{id_offre} passée en {LIBELLES[statut]} : {intitule}" + (f", {entreprise}." if entreprise else ".")


def traiter(connexion, texte):
    # Renvoie la réponse du bot.
    texte = texte.strip()
    if correspondance := FORMAT_POSTULE.fullmatch(texte):
        return changer_statut(connexion, int(correspondance[1]), "postule")
    if correspondance := FORMAT_ECARTE.fullmatch(texte):
        return changer_statut(connexion, int(correspondance[1]), "ecartee")
    return f"Message non compris. {AIDE}"


def traiter_messages(connexion):
    # Messages d'un autre chat : ignorés. Les messages ne sont acquittés auprès de Telegram
    # qu'une fois traités : si la tâche plante, ils seront relus au passage suivant.
    chat_id = str(os.environ["TELEGRAM_CHAT_ID"])
    mises_a_jour = appeler("getUpdates", {"timeout": 0, "allowed_updates": ["message"]})
    traites = 0
    for mise_a_jour in mises_a_jour:
        message = mise_a_jour.get("message") or {}
        if str(message.get("chat", {}).get("id")) != chat_id or "text" not in message:
            continue
        reponse = traiter(connexion, message["text"])
        appeler("sendMessage", {"chat_id": chat_id, "text": reponse, "reply_parameters": {"message_id": message["message_id"]}})
        traites += 1
    if mises_a_jour:
        appeler("getUpdates", {"offset": mises_a_jour[-1]["update_id"] + 1, "timeout": 0, "limit": 1})
    return traites


if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as connexion:
        traites = traiter_messages(connexion)
    print(f"{traites} message(s) traité(s).")
