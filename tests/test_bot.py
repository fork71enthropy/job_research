import commun
import os

import psycopg

from veille.telegram import bot
from veille.etapes import collecte
from veille.config import DATABASE_URL

os.environ["TELEGRAM_CHAT_ID"] = "111"

with psycopg.connect(DATABASE_URL) as connexion:
    connexion.commit = lambda: None
    try:
        collecte.enregistrer(connexion, [commun.offre_test(1)])
        id_offre = connexion.execute("SELECT id FROM offres WHERE id_externe = 'test-1'").fetchone()[0]

        def statut():
            return connexion.execute("SELECT statut FROM offres WHERE id = %s", (id_offre,)).fetchone()[0]

        assert bot.traiter(connexion, f" #{id_offre} ").startswith(f"✅ #{id_offre} passée en postulé")
        assert statut() == "postule"
        assert bot.traiter(connexion, f"Écarte {id_offre}").startswith(f"✅ #{id_offre} passée en écartée")
        assert statut() == "ecartee"
        assert bot.traiter(connexion, "999999999").startswith("❓ Aucune offre #999999999")
        assert bot.traiter(connexion, "bonjour").startswith("Message non compris")

        # Un message d'un autre chat est ignoré ; tout est acquitté à la fin.
        appels = []

        def faux_appeler(methode, donnees):
            appels.append((methode, donnees))
            if methode == "getUpdates" and "offset" not in donnees:
                return [
                    {"update_id": 10, "message": {"message_id": 1, "chat": {"id": 999}, "text": str(id_offre)}},
                    {"update_id": 11, "message": {"message_id": 2, "chat": {"id": 111}, "text": str(id_offre)}},
                ]
            return {}

        bot.appeler = faux_appeler
        assert bot.traiter_messages(connexion) == 1
        assert statut() == "postule"
        envois = [d for m, d in appels if m == "sendMessage"]
        assert len(envois) == 1 and envois[0]["chat_id"] == "111"
        assert appels[-1] == ("getUpdates", {"offset": 12, "timeout": 0, "limit": 1}), appels[-1]
    finally:
        connexion.rollback()
print("Bot : OK")
