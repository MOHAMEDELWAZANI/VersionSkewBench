<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/illustrations/entrepot-nuit.svg">
  <img src="docs/illustrations/entrepot.svg" width="100%" alt="VersionSkewBench · Systèmes multi-agents · ENSAO · 8 agents, 7 scénarios et 680 commandes">
</picture>

<p align="center">
  <a href="docs/Rapport-VersionSkewBench.pdf"><strong>Rapport du projet · PDF · 35 pages</strong></a> &nbsp; · &nbsp;
  <a href="SOUTENANCE.md">Guide de soutenance</a> &nbsp; · &nbsp;
  <a href="results/comparison.csv">Résultats CSV</a> &nbsp; · &nbsp;
  <a href="results/traces.json">Traces JSON</a>
</p>

**Amal et Youssef commandent le dernier ordinateur de l’entrepôt. Tous deux reçoivent une confirmation.** À quel moment pouvait-on déjà prouver qu’il y avait une erreur ?

VersionSkewBench reproduit ce défaut en mettant à jour les agents d’un entrepôt un par un. Le banc compare chaque réponse aux effets observés sur le stock, la préparation et la facturation. Dès la première vente, le registre révèle une **erreur silencieuse**. La commande d’Amal est confirmée, mais personne n’a réservé son ordinateur.

## Voir le problème en trois minutes

Avec **Docker Compose v2**, ouvrir un terminal à la racine du dépôt et lancer les dix services. La démonstration fonctionne sans clé API.

```bash
docker compose up --build -d
docker compose ps
```

1. Ouvrir [la relecture du lot de référence](http://127.0.0.1:8080/interfaces). Choisir **Coordinateur en premier**, **étape 1**, **Aucun contrôle**.
2. Sélectionner **Amal**. Déplier **Stock** dans le journal A2A. La requête contient `skill=check` et `reserve=true`. La réponse vaut `available=true`, mais il reste une unité de P17 et la réservation est absente.
3. Cliquer sur **Diagnostic local**. Examiner les **Observations MCP**, puis télécharger le rapport JSON. La relecture d’un rapport conserve sa source et ses compteurs.
4. Fermer la commande et passer à **Négociation et repli** sans changer d’étape. Le coordinateur choisit `hold_one`. Amal obtient la dernière unité et Youssef reçoit un refus justifié.

![Le stock V1 ignore la demande de réservation dans check. Avec hold_one, une seule des deux commandes est confirmée.](docs/illustrations/reservation.svg)

**Sans Docker**, télécharger le dépôt, extraire les fichiers et ouvrir [web/interfaces.html](web/interfaces.html) dans Chrome. Les 680 commandes sont intégrées à la page. Le diagnostic et les nouvelles expériences nécessitent les services.

<details>
<summary><strong>Changer de port, relancer ou arrêter la plateforme</strong></summary>

Le tableau de bord est le seul service publié sur la machine hôte. Si le port 8080 est occupé, définir `WAREHOUSE_PORT=8081` dans un fichier local `.env` à la racine, puis relancer `docker compose up -d`. Ouvrir ensuite [la relecture sur le port 8081](http://127.0.0.1:8081/interfaces).

Pour arrêter les services, lancer `docker compose down`. Les volumes `reports` et `diagnoses` conservent respectivement le dernier lot et les rapports de diagnostic. Les fichiers de référence restent dans [results](results/).

</details>

## Comment les agents coopèrent

![Le coordinateur appelle les six spécialistes de l’entrepôt. Après l’audit, il peut déléguer une enquête à un huitième agent qui consulte le serveur MCP.](docs/illustrations/architecture.svg)

Le tableau de bord pilote l’expérience et l’audit. Les **sept agents métier** exécutent les commandes. Le **huitième agent** enquête après le calcul du score. Le tableau et le serveur MCP complètent les dix services du déploiement.

| Mécanisme | Rôle dans le projet | Point d’entrée |
|---|---|---|
| A2A | Découvrir les cartes, déléguer les opérations et suivre une tâche de diagnostic jusqu’à son artefact JSON | [Coordinateur](agents/coordinator.py) · [Délégation](protocol/diagnosis.py) |
| MCP | Lire les traces, cartes, réservations et indicateurs à travers dix outils en lecture seule | [Serveur](diagnostic/server.py) · [Outils](diagnostic/evidence.py) |
| ReAct | Choisir une observation, examiner son résultat et décider de la prochaine action | [Boucle d’enquête](diagnostic/investigate.py) |
| Gemini | Analyser les observations en français ou en anglais et soumettre une conclusion vérifiable | [Modèle](diagnostic/model.py) · [Validation](diagnostic/grounding.py) |

**Trois numérotations à distinguer.** V1 et V2 décrivent le comportement métier. A2A 0.3 et 1.0 définissent les échanges. Le numéro 0.3.22 désigne le SDK Python utilisé pour le profil 0.3. Dans le cas d’Amal, les deux agents communiquent en A2A 1.0. Le changement porte sur le sens de la requête de stock.

## Reproduire les 680 commandes

Dans [le tableau de bord en direct](http://127.0.0.1:8080/), choisir **Lancer un test** → **Banc complet** → **Les quatre stratégies** → graine **42**. À la fin du traitement, utiliser **Exporter** pour obtenir le lot complet. L’écran en direct affiche les 40 dernières commandes.

Les [sept scénarios](benchmark/cases.py) couvrent le coordinateur mis à jour en premier ou en dernier, un ordre aléatoire, un retour à V1, la coexistence des protocoles, une carte obsolète et une mise à niveau pendant une tâche. Pour changer une version à la main, choisir **Flux manuel**, lancer une stratégie, ouvrir un agent puis cliquer sur **Passer en V2** ou **Passer en V1**.

| Stratégie | Erreurs silencieuses | Échecs explicites | Blocages | Décisions correctes en versions mixtes | Score S |
|---|---:|---:|---:|---:|---:|
| Aucun contrôle | 23 | 30 | 0 | 67 / 120 | 55,83 % |
| Protocole seul | 23 | 28 | 2 | 67 / 120 | 55,83 % |
| Carte et capacités | 0 | 5 | 54 | 61 / 120 | 50,83 % |
| Négociation et repli | 0 | 0 | 0 | 120 / 120 | **100 %** |

Les trois colonnes d’incidents portent sur **170 commandes par stratégie**. Le [score S](benchmark/metrics.py) porte uniquement sur les **120 commandes en versions mixtes**. Un refus justifié compte comme une décision correcte.

La validation des cartes supprime les erreurs silencieuses du lot, au prix de 54 blocages. Les 74 adaptations de la dernière stratégie rétablissent les décisions attendues sur ces scénarios. Ce résultat dépend des correspondances prévues dans [les règles de compatibilité](protocol/compatibility.py).

[Auditer une commande](benchmark/audit.py) · [Consulter les 680 lignes](results/orders.csv) · [Examiner les indicateurs](results/comparison.csv)

## Quand Gemini se trompe

Les deux essais en direct avec le validateur structuré ont donné le même résultat pour Amal. Gemini a correctement identifié **cinq champs sur six**, dont `check`, l’absence de réservation et le repli `hold_one`. Il a attribué la panne au protocole alors que le stock V1 avait répondu à une simple consultation.

L’agent a signalé le champ `cause`, écarté cette conclusion et affiché **Règles locales**. Les six contrôles portent sur ce défaut de stock V1. Les tests hors ligne ont accepté 36 réponses conformes et isolé les 216 erreurs introduites en modifiant un champ à la fois. Le [rapport, section 4.5](docs/Rapport-VersionSkewBench.pdf#page=30) distingue ces tests des appels en direct.

<details>
<summary><strong>Activer Gemini sur sa machine · facultatif</strong></summary>

Créer `.env` à partir de [.env.example](.env.example) uniquement si le fichier local n’existe pas déjà. Renseigner sa propre clé dans `GEMINI_API_KEY`, puis lancer `docker compose up -d diagnostic`. Seul le conteneur de diagnostic reçoit la clé. Ne jamais partager le fichier `.env`.

Le bouton **Interroger Gemini** demande confirmation. Les observations ciblées et la question sont transmises à Google. Les appels peuvent être facturés. Éviter toute donnée personnelle. **Relire le dernier rapport** ne contacte pas le modèle.

| Paramètre | Valeur par défaut |
|---|---|
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` |
| `DIAGNOSTIC_ENABLED` | `true` |
| `DIAGNOSTIC_MAX_STEPS` | 8 |
| `DIAGNOSTIC_TIMEOUT` | 60 secondes |
| `DIAGNOSTIC_MAX_TOKENS` | 8 192 jetons estimés |

Les deux relances possibles sur erreur 503 comptent dans la limite d’appels. L’estimation des jetons ne garantit pas un plafond de facturation. Une clé absente ou une indisponibilité du modèle déclenche le diagnostic local si les preuves sont accessibles.

</details>

<details>
<summary><strong>Contrats, cartes et conservation des preuves</strong></summary>

Le stock V2 accepte `reserve_inventory_v2` et la forme historique `check` avec `reserve=true`. Répéter une requête identique conserve une seule réservation. Réutiliser le même identifiant avec un contenu différent provoque un rejet. Le stock V1 réserve avec `hold_one` et ignore volontairement l’option ajoutée à `check`.

Le coordinateur découvre la carte de diagnostic, puis délègue avec `message/send`. Le tableau interroge `tasks/get` et peut demander `tasks/cancel`. L’agent conserve les 128 dernières tâches en mémoire, dont quatre enquêtes actives au maximum. L’artefact persistant est consultable par identifiant.

Les quatre outils instantanés décrivent les cartes et les services actuels. Les six outils historiques sont disponibles pour l’enquête sur le lot enregistré. Pour le dernier export, chaque consultation vérifie l’empreinte du fichier. Son remplacement interrompt l’enquête. Une comparaison entre stratégies exige une même commande, un même scénario, une même étape et les mêmes versions.

</details>

## Vérifier son installation

Exécuter ces contrôles quand le tableau de bord est inactif. Le premier modifie le stock de démonstration et rétablit les versions initiales. Le deuxième teste une enquête locale et sa relecture. Le troisième lance le service temporaire d’interopérabilité.

```bash
docker compose exec dashboard python verify_live.py
docker compose exec diagnostic python -m diagnostic.verify
docker compose --profile verification run --build --rm interop
```

Le profil A2A 1.0 du banc utilise un codec local. L’essai d’interopérabilité associe les SDK JavaScript 1.0.0 et 0.3.13 au SDK Python 0.3.22. Les échanges [JavaScript](results/interop-chrome.json) et [Python](results/interop-python.json) sont archivés séparément du lot de référence.

<details>
<summary><strong>Exécuter les 45 tests et reproduire le banc hors ligne</strong></summary>

Avec Python 3.12 dans un environnement virtuel, depuis la racine du dépôt, lancer les commandes suivantes. Les tests automatisés ne contactent pas Gemini.

```bash
python -m pip install -r requirements.txt -r diagnostic/requirements.txt
python -m unittest discover -v
python tests/check_evidence.py
python main.py run --offline --output runs
```

Les tests multiprocessus utilisent des tubes POSIX. Sans les dépendances du diagnostic, certains tests sont ignorés. Le fichier `runs/dashboard.html` permet de consulter le nouveau lot. Pour reconstruire la page autonome après une modification de [web](web/), exécuter `python -m console.page` puis `docker compose up -d --build --no-deps dashboard`.

</details>

---

**École Nationale des Sciences Appliquées d’Oujda · IDSCC5 · Systèmes multi-agents · 2026–2027**

Mohamed Wazane · Mohammed Saidi · Oussama El Moussaoui · Houcein Benhaddou<br>
Encadré par le Pr. Abdelmounaim Kerkri
