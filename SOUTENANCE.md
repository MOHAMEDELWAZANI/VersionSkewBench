# Défendre VersionSkewBench

## La question à poser au jury

Deux personnes commandent le dernier ordinateur. Les deux reçoivent une confirmation. Quelle observation permettait de détecter le défaut dès la première vente ?

Montrer la commande d’Amal dans la relecture, scénario « Coordinateur en premier », étape 1, sans contrôle. Le stock V1 comprend la consultation mais ignore le champ de réservation envoyé par le coordinateur V2. La réponse « disponible » est techniquement vraie. Le registre indique encore une unité de P17 et aucune réservation. L’audit dispose déjà de la preuve avant l’arrivée de Youssef.

## Quatre interventions à répéter

| Durée | Démonstration | Idée à expliquer |
|---|---|---|
| 1 min | Montrer le stock, le coordinateur et les six délégations. | Chaque spécialiste décide à partir de son état local. Le coordinateur impose l’ordre de traitement. |
| 2 min | Ouvrir la trace d’Amal puis comparer avec Youssef. | Une méthode acceptée ne garantit pas la bonne interprétation d’un champ. |
| 2 min | Passer du contrôle de protocole à la carte, puis au repli. | La carte peut bloquer une vente. Le repli traduit l’intention vers une compétence disponible. |
| 2 min | Lancer le diagnostic local, ouvrir les observations, relire le rapport. | L’audit mesure, l’agent enquête. Identifier la source affichée. Terminer par une limite expérimentale. |

Sur la commande d’Amal, ouvrir le détail de validation. Gemini choisit six valeurs, dont la compétence réellement transmise et le repli. La trace distingue l’intention `reserve_inventory_v2` de l’appel `check`. Le programme compare chaque valeur aux preuves et formule localement la conclusion vérifiée. Une tâche A2A terminée peut aussi contenir un rapport local si la validation a échoué.

Pour une démonstration Gemini autorisée, demander « Pourquoi le stock valide-t-il la demande sans réserver P17 ? ». Vérifier la source du rapport. Si elle indique les règles locales, expliquer le motif du repli. Ne jamais attribuer à Gemini un texte issu de règles ou présenter une relecture comme un appel en direct.

## PEAS appliqué au projet

| Élément | Coordinateur | Agent de diagnostic |
|---|---|---|
| Performance | Décisions conformes, absence de doubles ventes, coût des échanges | Explication étayée, pertinence du repli, délai, coût en appels et jetons |
| Environnement | Six spécialistes, commandes et changements de version | Traces enregistrées, audit, serveur MCP et service de modèle |
| Actionneurs | Lire une carte, déléguer, bloquer ou utiliser un repli | Sélectionner un outil, demander une observation, remettre un rapport |
| Capteurs | Cartes, cache, réponses et erreurs A2A | Demande, observations MCP, résultats et erreurs des outils |

L’entrepôt est partiellement observable. Le coordinateur doit raisonner à partir d’une carte qui peut vieillir. L’environnement est dynamique car une version peut changer pendant la tâche. Il est séquentiel car la réservation d’Amal modifie le résultat attendu pour Youssef. Les règles locales sont déterministes pour un état et une entrée fixés.

## Où se situe l’autonomie ?

Le stock garde un état. Il vérifie une quantité et décide de réserver, de refuser ou de restituer une réponse déjà enregistrée. Le coordinateur suit un parcours prédéfini et choisit une opération selon la politique et la carte. Son autonomie est limitée par les correspondances écrites dans le code.

En mode Gemini, le diagnostic démarre par le verdict audité. Le modèle sélectionne ensuite une observation, reçoit le résultat et peut réviser l’action suivante. Cette boucle ReAct s’arrête au rapport, au délai ou au budget. En mode local, l’ordre des consultations est programmé. Les deux modes exposent les preuves utilisées.

## Distinguer les protocoles

- **A2A** relie les agents. Les commandes courtes utilisent un Message. Une investigation plus longue obtient un identifiant de Task. Le coordinateur peut lire son état ou demander son annulation. Un Artifact livre le rapport.
- **MCP** permet au diagnostic d’appeler des fonctions typées. Le serveur fournit les données. La sélection d’un outil appartient au client et au modèle dans la boucle ReAct.
- **JSON-RPC** décrit la requête, sa méthode, son identifiant et le résultat ou l’erreur. **HTTP** transporte ces échanges.
- **Versions**. V1 et V2 désignent les règles métier. A2A 0.3 et 1.0 déterminent notamment la forme des messages. Une version du SDK identifie la bibliothèque utilisée. Deux agents sur le même protocole peuvent diverger sur la signification de « réserver ».

Le scénario de la collecte illustre une incompatibilité de protocole. Montrer la méthode « SendMessage » puis l’adaptation vers « message/send ». Le banc utilise un codec local pour son profil 1.0 et les modèles officiels Python pour 0.3. Le test JavaScript est distinct du lot de référence.

## Justifier les résultats

Sept scénarios et quatre stratégies produisent 680 décisions, soit 170 par stratégie. Seules 120 décisions par stratégie concernent une étape en versions mixtes. Le numérateur de S compte les décisions conformes, dont les refus justifiés.

| Politique | Calcul de S | Erreurs silencieuses sur 170 | Échecs explicites | Blocages |
|---|---:|---:|---:|---:|
| Sans contrôle | 67/120 = 55,83 % | 23 | 30 | 0 |
| Protocole seul | 67/120 = 55,83 % | 23 | 28 | 2 |
| Carte | 61/120 = 50,83 % | 0 | 5 | 54 |
| Négociation et repli | 120/120 = 100 % | 0 | 0 | 0 |

**Pourquoi la carte supprime-t-elle les erreurs silencieuses tout en réduisant S ?** Elle bloque 54 commandes. Certains blocages empêchent même de retourner une rupture de stock attendue. Distinguer la prévention d’un résultat dangereux et la capacité à terminer correctement.

**Pourquoi ne pas confier le verdict à Gemini ?** Deux appels peuvent donner des formulations et des interprétations différentes. Les mêmes entrées expérimentales doivent conserver le même verdict. Le modèle reçoit donc un audit calculé indépendamment.

**Le score de 100 % est-il généralisable ?** Il concerne les scénarios, commandes, adaptations et instants de bascule testés. Une bascule après la dernière lecture de carte peut encore invalider la décision. Une piste consiste à exiger une preuve de réservation avant la collecte. Le banc change le comportement d’un processus déjà chargé. Il ne mesure pas une migration de conteneur.

**Comment évaluer l’agent de diagnostic ?** Constituer des cas annotés indépendamment avec panne de protocole, carte obsolète, réservation absente, erreur de zone et commandes témoins. Comparer les règles et le modèle sur les mêmes cas en plusieurs essais. Relever la cause correctement identifiée, les affirmations sans preuve, les actions pertinentes, les jetons et le temps. Ce protocole reste à exécuter. Le score S concerne uniquement l’entrepôt.

## Révision ciblée

Relire les diapositives 8 à 18 de « Agents » pour la rationalité et PEAS. Dans « Les agents LLM », revoir la boucle de la diapositive 6, le superviseur de la 26, les protocoles des 27 à 36 et l’évaluation de la 43. Relier le TP4 à la sélection dynamique des observations et le TP5 aux outils déclarés dans diagnostic/server.py.
