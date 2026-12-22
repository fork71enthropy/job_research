import json
import os
import sys
import time
import urllib.error
import urllib.request

import veille.config  # noqa: F401  (charge le .env)

PAUSE_AVANT_NOUVELLE_TENTATIVE = 5


def appeler(methode, donnees, delai=30):
    # Appel brut à l'API Bot. Contrairement à envoyer(), une erreur remonte.
    requete = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{methode}",
        data=json.dumps(donnees).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    for tentative in range(2):
        try:
            with urllib.request.urlopen(requete, timeout=delai) as reponse:
                resultat = json.load(reponse)
            break
        except urllib.error.HTTPError as erreur:
            # Le corps de la réponse ne contient pas le token (seule l'URL le contient).
            resultat = json.load(erreur)
            break
        except OSError:
            # Coupure réseau passagère (connexion réinitialisée, délai dépassé) : une seule nouvelle tentative.
            if tentative == 1:
                raise
            time.sleep(PAUSE_AVANT_NOUVELLE_TENTATIVE)
    if not resultat.get("ok"):
        raise RuntimeError(f"Telegram {methode} : {resultat.get('description')}")
    return resultat["result"]


def envoyer(message):
    # Un échec d'envoi ne doit jamais faire planter le pipeline : on l'affiche et on continue.
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        print(f"[Telegram non configuré] {message}", file=sys.stderr)
        return False
    try:
        appeler("sendMessage", {
            "chat_id": os.environ["TELEGRAM_CHAT_ID"],
            "text": message,
            "link_preview_options": {"is_disabled": True},
        })
        return True
    except (OSError, RuntimeError, ValueError) as erreur:
        print(f"[Telegram en échec : {erreur}] {message}", file=sys.stderr)
        return False


def alerter(message):
    return envoyer(f"⚠️ Veille alternance\n{message}")


if __name__ == "__main__":
    ok = envoyer("✅ Test du bot de la veille alternance.")
    print("Message envoyé." if ok else "Échec de l'envoi (voir ci-dessus).")
