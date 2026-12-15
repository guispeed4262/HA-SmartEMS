# HA SmartEMS 7.2

Home Assistant custom integration for Huawei Solar, Solcast and Open-Meteo. Version 7.2 runs in simulation. Huawei retains control of the battery during normal operation, Home Assistant restarts and outages.

## Installation HACS

1. Dans **HACS → Dépôts personnalisés**, ajouter `https://github.com/guispeed4262/HA-SmartEMS`, catégorie **Intégration**.
2. Télécharger la version de la branche `main` (7.2.0) et redémarrer Home Assistant.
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

La simulation recommande de laisser Huawei en autoconsommation en HP, au seuil de réserve ou lorsque l’énergie solaire restante peut remplir la batterie. En HC, elle peut recommander de préserver la batterie pour les heures pleines. Le sélecteur de stratégie permet de comparer avec l’autoconsommation seule. Les états et décisions sont archivés avec les relevés. La recharge réseau automatique est désactivée. La commande manuelle reste conditionnée à une validation sur matériel.

## Migration V6.1

Conserver le package YAML et sa carte durant la comparaison. Activer **Importer l’historique V6.1 disponible** pendant que ses entités sont encore présentes. SmartEMS importe les références matin et veille restaurées, l’historique horaire disponible et les bilans journaliers conservés dans les attributs des capteurs existants. Les bilans contiennent les totaux et les écarts. Les courbes historiques sont disponibles uniquement pour les captures dont le détail horaire a été conservé. Les fichiers V6.1 et leurs données Recorder restent en place.

Les nouvelles captures sont conservées sur 365 jours. Les échantillons de puissance de plus de deux jours sont résumés à une valeur par heure, avec conservation du bilan financier et des changements de décision. Le panneau permet de sélectionner une date et une référence, d’afficher les séries individuellement, de zoomer, de basculer entre courbes et histogrammes et d’exporter les données affichées en CSV. Les statistiques de précision comparent les deux modèles sur les jours disposant d’une production réelle et de références comparables.

## Licence

MIT pour HA SmartEMS. Apache ECharts 5.6.0 est distribué localement avec sa licence Apache 2.0 et son fichier NOTICE.

### Retrouver les vues Huawei

Le volet SmartEMS inclut **Vue générale**, **Onduleurs**, **Historique** et **Prévisions et simulation**. Les trois premières vues reprennent les capteurs existants et l’historique Recorder via les cartes Home Assistant. Elles utilisent les entités configurées et, lorsque ces entités existent, les compteurs d’énergie et diagnostics du tableau V6.1.

L’onglet **Panneaux** charge la carte personnalisée Toiture à partir de la configuration et des ressources Lovelace existantes. Il réutilise la disposition et les capteurs de cette carte. Le tableau Photovoltaïque d’origine doit rester présent pour cette fonctionnalité. S’il est déclaré comme tableau distinct avec un titre contenant « Photovoltaïque », SmartEMS affiche un lien direct. Pour Solcast, l’import V6.1 permet de reprendre le détail de ses captures Aujourd’hui et Demain lorsque le cache Solcast ne fournit pas de série horaire.


## Recharge EV et décisions en 7.2

Configurer dans les options les capteurs de puissance, compteur cumulatif d’énergie importée par la borne, session en Wh/kWh avec date de début, et connexion (binaire ou état EVCC A/B/C/D). Renseigner les tarifs en €/kWh, remboursement compris. Le taux employeur par défaut est nul. Les modifications valent pour les prochains relevés. La simulation utilise un plafond EV de 3 700 W et une temporisation de 120 s modifiables. Le seuil solaire est de 1 400 W. Aucun ordre matériel n’est envoyé.

Les changements de capteur sont regroupés sur deux secondes. Les relevés et la sauvegarde restent à la minute. La chronologie distingue les simulations des blocages. La cible batterie indique une limite de décharge, la cible solaire un SOC théorique hors pertes et usages.

Dans Recharge EV, choisir une date pour consulter le jour et les cumuls à cette date dans les 365 jours conservés. Les intervalles dépassant deux minutes et les baisses de compteur sont exclus. L’intervalle de minuit est affecté au nouveau jour. Les sessions sont dédupliquées par début observé. Les parts PV, batterie, HP et HC sont estimées. Le coût inclut le manque à gagner sur injection. Le solde est masqué si une part est non valorisée. Un historique absent ne peut pas être reconstitué automatiquement.
