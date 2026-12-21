import commun

import psycopg

import alerte
import collecte
from config import DATABASE_URL

# Tout se passe dans une transaction annulée à la fin : les vraies offres ne bougent pas.
# Les scores de test dépassent 40 pour passer devant les vraies offres du jour.
with psycopg.connect(DATABASE_URL) as connexion:
    connexion.commit = lambda: None
    try:
        collecte.enregistrer(connexion, [commun.offre_test(i) for i in range(8)])
        for i in range(8):
            connexion.execute("UPDATE offres SET score = %s, justification = 'Test.' WHERE id_externe = %s",
                              (1000 + i, f"test-{i}"))
        # Offre au meilleur score mais absente de la collecte du jour : jamais proposée.
        connexion.execute("UPDATE offres SET score = 2000, date_derniere_vue = now() - interval '2 days' WHERE id_externe = 'test-0'")
        # Offre déjà postulée : jamais proposée.
        connexion.execute("UPDATE offres SET score = 2001, statut = 'postule' WHERE id_externe = 'test-1'")

        messages = []
        assert alerte.envoyer_alerte(connexion, envoi=lambda m: messages.append(m) or True) == 5
        envoyees = [r[0] for r in connexion.execute(
            "SELECT id_externe FROM offres WHERE source = 'test' AND statut = 'envoyee' ORDER BY score DESC").fetchall()]
        assert envoyees == ["test-7", "test-6", "test-5", "test-4", "test-3"], envoyees
        assert messages[0].startswith("🎓 Alternance : les 5 meilleures offres du jour") and "https://test.invalid/7" in messages[0]

        # Le lendemain, les offres déjà envoyées ne reviennent pas.
        messages.clear()
        alerte.envoyer_alerte(connexion, envoi=lambda m: messages.append(m) or True)
        assert "test.invalid/7" not in messages[0] and "test.invalid/2" in messages[0], messages[0]

        # Envoi Telegram en échec : rien ne passe en envoyée.
        connexion.execute("UPDATE offres SET statut = 'nouvelle' WHERE id_externe = 'test-7'")
        try:
            alerte.envoyer_alerte(connexion, envoi=lambda m: False)
        except RuntimeError:
            pass
        else:
            raise AssertionError("un échec d'envoi doit lever une erreur")
        assert connexion.execute("SELECT statut FROM offres WHERE id_externe = 'test-7'").fetchone()[0] == "nouvelle"
    finally:
        connexion.rollback()
print("Alerte : OK")
