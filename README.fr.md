# RENA-Watch

**Une entreprise inadmissible peut-elle encore obtenir des marchés publics au Québec?**  
Étude du 27 décembre 2021 au 26 décembre 2026 inclusivement · Collecte du 27 décembre 2026  
[English](README.md) · [Tableau interactif](reports/dashboard.html) · [Rapport technique](reports/TECHNICAL_REPORT.md)

**Des décisions publiques établissent des cas précis.** L’Autorité des marchés publics (AMP) a constaté la poursuite d’une location au-delà du délai applicable. Dans un autre dossier, l’AMP rapporte l’octroi de sous-contrats publics à une entreprise déjà inscrite. Une recherche limitée aux nouvelles attributions au titulaire principal peut manquer les deux situations. [Ordonnance, p. 1–4](https://www.amp.quebec/sites/default/files/2026-11/ordonnance-2026-07-mcgill.pdf) · [Décision sur des sous-contrats](https://www.amp.quebec/decisions/exclusions/les-entreprises-geniam)

**L’étude n’établit aucun nouveau cas de fraude ni de contrat conclu en contravention à une interdiction.** Les cinq lignes à vérifier concernent trois questions. Quand le contrat a-t-il lié les parties? Quel numéro d’entreprise devait être utilisé après une fusion? À quelle date l’inscription a-t-elle pris fin?

| Indicateur | Résultat |
|---|---:|
| Avis distincts dans la sélection des attributions | 271 850 |
| Lignes d’attribution retenues | 326 299 |
| NEQ distincts au RENA sur la période | 3 958 |
| Périodes reconstituées qui touchent la fenêtre, dont six sans NEQ | 3 982 |
| Lignes dont le NEQ déclaré et la date concordent avec une période à vérifier | 5 |
| Valeur initiale publiée pour ces lignes | 594 429,10 $ |
| Clôtures d’appels à vérifier | 12 |
| Modifications de contrats antérieurs à vérifier | 11 |

Trois des cinq lignes dépendent du seul relevé de juillet 2022. Deux résistent au retrait successif de chacun des 26 relevés. [Tests de sensibilité](benchmark/README.md)

Ces catégories se recoupent. Une clôture ne donne pas l’heure du dépôt. La date de fin dans un système administratif ne permet pas de dater les travaux. Aucune perte ne peut être déduite des montants affichés.

**Le fichier courant ne suffit pas pour examiner le passé.** Au 31 mars 2022, l’AMP indique 2 214 inscriptions. En remontant dans le temps à partir du dernier fichier, on en retrouve 115. Les archives portent le résultat à 2 211, sans garantir l’identité de toutes les entreprises présentes à cette date. [Rapport annuel, p. 39](https://www.amp.quebec/sites/default/files/2024-09/rapport_annuel_amp_2021-2022_web.pdf#page=39)

Dans le premier échantillon apparié, une entreprise inscrite sur 34 et 18 entreprises comparables sur 34 obtiennent une attribution dans l’année suivante. Avec des pièces supplémentaires, les proportions sont de 2 sur 36 et de 19 sur 36. L’écart évoluait déjà avant l’inscription. Cette comparaison ne mesure donc pas l’effet causal du RENA.

## Utilisation

Télécharger le dossier et ouvrir `reports/dashboard.html` dans un navigateur. Les graphiques fonctionnent hors ligne. Pour vérifier les tableaux, à la racine du dépôt avec Python 3.12 ou une version ultérieure, exécuter ces commandes.

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests
python3 -m rena_watch.example
python3 -m rena_watch.verify
```

Le [guide de reproduction](docs/REPLAY.md) décrit les sources datées et les dépendances requises pour refaire le traitement complet. La documentation technique est en anglais. Le [tableau des règles](legal_rules.csv) renvoie aux textes officiels. Les données nominatives et les pièces de vérification demeurent séparées.

Le RENA et l’autorisation de contracter répondent à deux questions différentes. Une absence dans l’un des fichiers ne règle pas l’autre question. Ne pas nommer de fournisseur dans les demandes de modification du code ou les discussions publiques. [Précautions](ETHICS.md) · [Communication responsable](RESPONSIBLE_DISCLOSURE.md) · [Limites](LIMITATIONS.md)
