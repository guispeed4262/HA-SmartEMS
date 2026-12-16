# HA SmartEMS 8.0

**Démarrage en simulation, y compris après redémarrage.** Aucune commande Huawei ou Smappee en simulation. La consultation facultative du cache Solcast utilise un service de lecture. Les scripts de commande sont facultatifs et extérieurs à l’installation HACS.

## Installation HACS

1. Dans **HACS → Dépôts personnalisés**, ajouter `https://github.com/guispeed4262/HA-SmartEMS`, catégorie **Intégration**.
2. Télécharger la version de la branche `main` (8.0.1) et redémarrer Home Assistant.
3. Dans **Paramètres → Appareils et services → Ajouter une intégration**, sélectionner **HA SmartEMS**. Une installation SmartEMS existante se configure via ses options.
4. Ouvrir **SmartEMS** dans la barre latérale avec un compte administrateur.

## Accès kiosque

Dans les options de l’intégration, sélectionnez **Compte SmartEMS en lecture seule**, puis le compte Home Assistant dédié au kiosque. Les administrateurs et ce compte peuvent consulter le panneau. Le réglage expose l’entrée de menu aux comptes non administrateurs, et SmartEMS contrôle l’accès aux données côté serveur. Les réglages, la stratégie de simulation et la capture manuelle sont réservés aux administrateurs et aux automatismes système pour les actions qui les prennent en charge. La carte Toiture dépend également de l’accès du compte au tableau Photovoltaïque d’origine.

## Sources et tarifs

| Champ | Capteur à sélectionner |
| --- | --- |
| PV DC 1 / 2 | Puissance d’entrée PV par onduleur. Si seuls les courants et tensions des chaînes sont disponibles, utiliser un capteur calculé en W qui additionne V × A pour chaque entrée PV. |
| AC 1 / 2 | Puissance active AC par onduleur. La sortie AC de l’onduleur 2 peut inclure la décharge batterie. |
| Batterie | Puissance signée positive en charge et SOC en %. |
| Réseau | Puissance signée positive en injection. Les installations ayant la convention inverse peuvent fournir un capteur template qui inverse le signe. |
| Production réelle | Production journalière en kWh et compteur horaire Utility Meter ou historique horaire V6.1. Vérifier la source PV et l’absence de contribution batterie avant de l’associer. |
| Solcast | Capteurs aujourd’hui, demain et restant en kWh. L’option de lecture du cache récupère le détail P10/P50/P90 si le service Solcast est disponible. L’actualisation de Solcast se règle dans son intégration ou son automatisation existante. |
| Open-Meteo | Capteurs aujourd’hui, demain et restant en kWh. La ventilation horaire est lue depuis `wh_period` ou l’attribut V6.1 correspondant. |
| Tarifs | Prix variables complets d’achat en HP/HC et prix de revente, en €/kWh. Les plages sont éditables selon le contrat et appliquées dans le fuseau Home Assistant. |

Renseigner les tarifs facturés pour obtenir une estimation. Les montants affichés sont intégrés à partir des puissances observées et excluent les frais fixes. Les périodes sans échantillons et les intervalles traversant un changement de prix sont omis.

Le sélecteur permet de forcer la stratégie d’autoconsommation ou de comparer automatiquement cette dernière à la réserve HP. La charge réseau de la batterie est désactivée par défaut.

## Migration V6.1

Conserver le package YAML et sa carte durant la comparaison. Activer **Importer l’historique V6.1 disponible** pendant que ses entités sont encore présentes. SmartEMS importe les références matin et veille restaurées, l’historique horaire disponible et les bilans journaliers conservés dans les attributs des capteurs existants. Les bilans contiennent les totaux et les écarts. Les courbes historiques sont disponibles uniquement pour les captures dont le détail horaire a été conservé. Les fichiers V6.1 et leurs données Recorder restent en place.

Les nouvelles captures sont conservées sur 365 jours. Les échantillons de puissance de plus de deux jours sont résumés à une valeur par heure, avec conservation du bilan financier et des changements de décision. Le panneau permet de sélectionner une date et une référence, d’afficher les séries individuellement, de zoomer, de basculer entre courbes et histogrammes et d’exporter les données affichées en CSV. Les statistiques de précision comparent les deux modèles sur les jours disposant d’une production réelle et de références comparables.

## Licence

MIT pour HA SmartEMS. Apache ECharts 5.6.0 est distribué localement avec sa licence Apache 2.0 et son fichier NOTICE.

### Retrouver les vues Huawei

Le volet SmartEMS inclut **Vue générale**, **Onduleurs**, **Historique** et **Prévisions et simulation**. Les trois premières vues reprennent les capteurs existants et l’historique Recorder via les cartes Home Assistant. Elles utilisent les entités configurées et, lorsque ces entités existent, les compteurs d’énergie et diagnostics du tableau V6.1.

L’onglet **Panneaux** charge la carte personnalisée Toiture à partir de la configuration et des ressources Lovelace existantes. Il réutilise la disposition et les capteurs de cette carte. Le tableau Photovoltaïque d’origine doit rester présent pour cette fonctionnalité. S’il est déclaré comme tableau distinct avec un titre contenant « Photovoltaïque », SmartEMS affiche un lien direct. Pour Solcast, l’import V6.1 permet de reprendre le détail de ses captures Aujourd’hui et Demain lorsque le cache Solcast ne fournit pas de série horaire.


## Passage à la V8

1. Sauvegarder la configuration et le stockage HA avant mise à jour. Conserver l’entrée existante et son historique. Redémarrer HA après téléchargement de main et recharger le navigateur.
2. Dans les options vérifier le sens des puissances, les tarifs complets HP/HC, le prix d’injection et le calendrier local. Pour une simulation seule, laisser **Permettre l’armement manuel** décoché et les scripts vides. Aucun package supplémentaire à installer.
3. Renseigner la capacité, les plafonds de charge et décharge, la limite de l’onduleur, le rendement aller-retour et éventuellement le coût installé et les cycles de référence. Les valeurs proposées sont des hypothèses à adapter.
4. Pour la borne, choisir la puissance, le compteur cumulatif d’énergie importée, la session Smappee et l’état de connexion binaire ou EVCC A/B/C/D. Renseigner le remboursement en €/kWh. Les taux s’appliquent aux futurs relevés.
5. Ouvrir **Plan 48 h et bilans** pour les consignes, le profil et les scénarios. Vérifier le bandeau Simulation. Les changements de capteur sont regroupés sur deux secondes. L’archivage, le recalcul du plan et l’actualisation du panneau se font à la minute. La temporisation est conservée au dernier relevé enregistré.

### Modèles et interprétation

- Les horaires sont locaux avec calcul des durées en UTC. Les prévisions horaires Solcast et Open-Meteo fraîches sont combinées. Après trois jours exploitables, le ratio des sommes réel/prévu corrige le biais dans la plage 0,5 à 1,5. Les poids dépendent de l’erreur absolue moyenne corrigée sur les références du matin. Faute de données, les poids sont égaux. Une heure absente vaut zéro dans le scénario prudent et porte la mention ND. Avec aujourd’hui et demain seuls, les 48 heures ne sont pas toutes couvertes.
- Le profil domestique utilise la médiane des puissances hors EV par heure sur les 28 jours précédents ou la puissance de base configurable. Le plan compare sans stockage, autoconsommation et réserve des prochaines HP, avec valorisation du stock final au tarif d’achat minimal après rendement. Le choix automatique porte sur les deux scénarios avec batterie. La charge réseau exige une autorisation distincte, des HC, une prévision disponible pour la consigne et un écart tarifaire favorable après pertes.
- L’objectif EV est une énergie à ajouter au compteur à partir du branchement observé ou du début du suivi, renouvelée à l’heure de départ quotidienne. Zéro désactive l’objectif. Mode solaire seul par défaut. Sinon les créneaux les moins chers complètent le surplus pour atteindre l’objectif. Le courant est arrondi par ampères selon le paramètre W/A de la borne. La limite de décharge demandée est nulle pendant la recharge EV. Cela ne garantit pas l’origine physique de chaque kWh.
- Recharge EV distingue les sessions déclarées par la borne et les sessions reconstituées à partir des intervalles du compteur et de la puissance (> 50 W). Les pauses peuvent séparer les sessions. Courbe sur la date sélectionnée, export CSV des sessions jusqu’à cette date. Intervalles de plus de deux minutes et remises à zéro exclus. L’intervalle de minuit est imputé au nouveau jour. Les parts PV, batterie, HP et HC sont estimées. Coût partiel avec manque à gagner sur injection. Solde masqué si une part reste non valorisée.
- Les bilans batterie utilisent les puissances observées et un scénario sans batterie sur les intervalles disponibles, dans les 365 jours conservés. Le gain et la fraction du coût récupérée sont des estimations. Les cycles équivalents et la fraction des cycles de référence ne mesurent pas le SOH. Le rejeu par jour agrège le flux hors batterie par quart d’heure, au SOC minimum initial, avec hypothèse de puissance 0,5 C plafonnée par l’onduleur. Les archives V7 déjà réduites à l’heure ne permettent pas de recréer les courbes minute. Les lacunes ne sont pas interpolées.

### Pilotage facultatif réservé aux administrateurs

La simulation se suffit à elle-même. Le [package d’exemple](examples/smartems_adapter.yaml) montre un adaptateur local avec commandes en W/A, retour d’état et expiration. Il contient des identifiants fictifs. Il suppose des entités compatibles, notamment un véritable interrupteur de suspension EV et une commande effective de charge réseau. Vérifier les unités, les limites, le mode natif et la sémantique de ces entités sur son installation. Un simple réglage d’autorisation réseau ne garantit pas une charge forcée. Ne pas activer un adaptateur non validé.

- Configurer le capteur binaire de liaison Modbus et un retour de confirmation sensor ou input_text. Deux scripts distincts sont requis. Le premier reçoit request_id, lease_s (90), ev_a, discharge_w, grid_w, target_soc, mode, strategy et available_w. Le second reçoit request_id et doit suspendre l’EV, désactiver la charge réseau et rétablir les réglages natifs validés. Chaque script publie le jeton uniquement après vérification des états. L’exemple utilise script.smartems_apply, script.smartems_native et input_text.smartems_ack.
- Autorisation dans les options puis bouton **Armer le pilotage réel** sur l’appareil SmartEMS. Chaque redémarrage ou rechargement exige un nouvel armement. Le bouton **Arrêt et retour natif** met fin au pilotage. Un retour en échec bloque le réarmement. Après une coupure, vérifier les équipements puis utiliser ce bouton pour confirmer la restauration si une commande est restée en attente.
- Les mesures trop anciennes, une liaison en défaut ou une confirmation manquante (15 s) désarment le pilote et déclenchent une tentative de restauration si une commande a été engagée. Les baisses de limite peuvent être appliquées entre deux relevés. Pendant une transition temporisée, le pilote demande des limites nulles. En mode simulation aucune consigne n’est transmise.
- Le minuteur de l’exemple dépend de HA et ne peut pas intervenir pendant un arrêt complet de HA ou une coupure réseau. Prévoir une expiration autonome côté équipement avant emploi réel. Les états rapportés par l’intégration ne constituent pas une mesure indépendante de l’application physique.

### Vérifications

Depuis la racine, lancer `python -m unittest discover -s tests` puis `node tests/panel-unit.cjs`. Le test facultatif `node tests/panel-v8.cjs` requiert Playwright et Chromium. Les doublures de HA et du navigateur ne valident pas la compatibilité avec une installation réelle.

## Architecture de SmartEMS

[Rapport Graphify](graphify-out/GRAPH_REPORT.md) · [Graphe interactif](graphify-out/graph.html) · [Données JSON](graphify-out/graph.json) · [Manifeste](graphify-out/manifest.json)

Télécharger `graph.html` avec **Download raw file** et l’ouvrir localement dans un navigateur. Cette analyse de la [V8.0.0](https://github.com/guispeed4262/HA-SmartEMS/commit/089df55ee9102786df06cff255ba95162a3c9f18) couvre le code, les tests et l’exemple YAML. Les relations inférées restent à vérifier.

## Sources en 8.0.1

En simulation, SmartEMS complète les sources EV si un seul connecteur compatible est identifiable. Les choix explicites restent prioritaires. Si l’armement est autorisé, sélectionner manuellement les sources EV. Les cinq paramètres Huawei sont sélectionnables en lecture seule. La carte distingue les mesures Huawei des limites SmartEMS. Une donnée indisponible ne signifie pas que le véhicule est débranché.
