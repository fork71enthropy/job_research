import commun

import psycopg

from veille.etapes import alerte
from veille.etapes import collecte
from veille.config import DATABASE_URL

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

        # Doublons : même entreprise et même intitulé (casse, accents, mention H/F) par une autre source.
        assert alerte.cle_doublon({"entreprise": "FRAMATOME", "intitule": "Ingénieur Data (H/F)"}) == \
            alerte.cle_doublon({"entreprise": "Framatome", "intitule": "Ingenieur data F/H"})
        doublon_envoyee = commun.offre_test(20, source="test2", intitule="Offre de test 7")  # déjà envoyée sous test-7
        doublon_nouvelle = commun.offre_test(21, source="test2", intitule="offre de TEST 2 (H/F)")  # même jour que test-2
        collecte.enregistrer(connexion, [doublon_envoyee, doublon_nouvelle])
        connexion.execute("UPDATE offres SET score = 3000, justification = 'Test.' WHERE id_externe IN ('test-20', 'test-21')")
        connexion.execute("UPDATE offres SET score = 2999, statut = 'nouvelle' WHERE id_externe = 'test-2'")
        retenues = [o["url"] for o in alerte.selectionner(connexion)]
        assert "https://test.invalid/20" not in retenues, retenues
        assert retenues.count("https://test.invalid/21") + retenues.count("https://test.invalid/2") == 1, retenues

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
