# VersionSkewBench

**Projet 3 · Systèmes multi-agents · ENSAO · IDSCC5**

Mohamed Wazane · Mohammed Saidi · Oussama El Moussaoui · Houcein Benhaddou

Sept agents traitent les commandes d’un entrepôt pendant une mise à niveau progressive. Le banc compare les réponses A2A aux réservations de stock, aux colis et aux paiements effectivement enregistrés. Une commande confirmée sans réservation constitue une erreur silencieuse.

## Lancer la plateforme

Depuis ce dossier, avec Docker Compose v2, exécuter la commande suivante.

```bash
docker compose up --build -d
```

Ouvrir [le tableau de bord](http://127.0.0.1:8080/). Les sept agents s’exécutent dans des conteneurs distincts. Seul le tableau de bord est publié sur la machine locale. Les commandes et les paiements sont simulés.

- **Expérience automatique** — Cliquer sur **Lancer un test**, puis choisir **Coordinateur en premier** et **Aucun contrôle**. Ouvrir une commande pour examiner le journal A2A. Cliquer sur un agent pour consulter sa version, ses compétences et sa carte JSON.
- **Mise à niveau manuelle** — Choisir **Flux manuel** avec une seule stratégie. Pendant l’arrivée des commandes, cliquer sur un agent puis sur **Passer en V2** ou **Passer en V1**. Le flux reprend les versions présentes et réinitialise le stock à chaque série de cinq commandes.
- **Comparaison complète** — Choisir **Banc complet**, **Les quatre stratégies** et la graine 42. Chaque expérience automatique démarre en V1. Le tableau en direct montre les 40 dernières commandes au maximum. **Exporter** donne accès au lot complet après exécution.

Pour arrêter les services, exécuter `docker compose down`. Les fichiers du dernier lot restent dans le volume Docker `reports`.

## Rejouer une erreur silencieuse

Ouvrir [la relecture Docker](http://127.0.0.1:8080/interfaces) ou ouvrir directement [web/interfaces.html](web/interfaces.html) dans Chrome hors connexion. Cette page embarque le lot enregistré et fonctionne sans serveur.

1. Sélectionner **Coordinateur en premier**, **Aucun contrôle**, étape 1. Le coordinateur est en V2 et le stock en V1.
2. Cliquer sur **Amal**. La commande du dernier article P17 est confirmée. Pourtant, la réservation est absente. Déplier la ligne **Stock** pour examiner la requête et sa réponse.
3. Conserver l’étape 1 et choisir **Négociation et repli**. Le coordinateur utilise la compétence de réservation disponible. Amal obtient le dernier article et Youssef reçoit une réponse de rupture de stock.

## Résultats

Les sept scénarios couvrent le coordinateur mis à jour en premier ou en dernier, un ordre aléatoire, un retour à V1, la coexistence d’A2A 0.3 et 1.0, une carte obsolète et une mise à niveau en cours de tâche.

Chaque stratégie traite 170 commandes, dont 120 avec des versions mixtes. Le score S est la proportion de décisions métier correctes parmi ces 120 commandes. Un refus justifié par une rupture de stock compte comme une décision correcte.

| Stratégie | Erreurs silencieuses sur 170 | Échecs explicites sur 170 | Blocages sur 170 | Décisions correctes en versions mixtes | S |
|---|---:|---:|---:|---:|---:|
| Aucun contrôle | 23 | 30 | 0 | 67 / 120 | 55,83 % |
| Protocole seul | 23 | 28 | 2 | 67 / 120 | 55,83 % |
| Carte et capacités | 0 | 5 | 54 | 61 / 120 | 50,83 % |
| Négociation et repli | 0 | 0 | 0 | 120 / 120 | 100 % |

La validation des cartes élimine les erreurs silencieuses mais bloque 54 commandes. Sur ce lot, les 74 replis rétablissent les décisions attendues. Cette mesure porte sur les incompatibilités et les commandes définies dans le banc.

Les [indicateurs](results/comparison.csv), les [commandes](results/orders.csv) et les [traces détaillées](results/traces.json) proviennent de la même exécution Docker. Les durées varient selon la machine.

## Vérifications

Une fois les services démarrés et le tableau inactif, vérifier les échanges réseau. Ce test modifie le stock de démonstration. Il rétablit les versions initiales à la fin.

```bash
docker compose exec dashboard python verify_live.py
```

Le profil Docker installe `a2a-sdk==0.3.22` pour la validation des messages A2A 0.3. Le format A2A 1.0 utilise un codec local. Les fichiers [interop-chrome.json](results/interop-chrome.json) et [interop-python.json](results/interop-python.json) documentent un essai séparé avec les SDK JavaScript et un échange avec le système Python.

Avec Python 3.11 ou ultérieur, les commandes suivantes exécutent les tests, contrôlent les résultats fournis puis reproduisent le banc en mémoire.

```bash
python3 -m unittest discover -v
python3 tests/check_evidence.py
python3 main.py run --offline --output runs
```

Sans le SDK Python, les tests locaux utilisent le codec de secours et ignorent le test réservé au SDK. Les tests multiprocessus utilisent des tubes POSIX. Le fichier `runs/dashboard.html` permet de relire le nouveau lot.

## Organisation du code

| Dossier | Fonction |
|---|---|
| [agents](agents) | Coordination, commande, stock, collecte, routage, emballage et facturation |
| [protocol](protocol) | Cartes, compatibilité, messages JSON-RPC et transport HTTP |
| [benchmark](benchmark) | Scénarios, exécution, audit métier, mesures et exports |
| [console](console) et [web](web) | API du tableau, interface, illustrations et polices |
| [lab](lab) et [tests](tests) | Tests de concurrence, changements de version et interopérabilité |

Après une modification de l’interface, exécuter `python3 -m console.page` pour régénérer la page autonome, puis `docker compose up -d --build --no-deps dashboard` pour actualiser un tableau déjà déployé.
