# Grammaire du DSL — KPI Compiler

> Document de référence du langage DSL créé pour ce projet : syntaxe complète (EBNF),
> mots-clés, règles sémantiques et exemples. Ce DSL est traduit en SQL par `modules/compiler/`
> et généré à partir du français par `modules/nl2script/`.

---

## 1. Principes de conception

- **Vocabulaire en français**, pensé pour rester simple à mémoriser.
- **Opérateurs de comparaison et logiques inspirés du langage C** (`==`, `!=`, `&&`, `||`, `!`).
- **Jamais de `FROM`/`JOIN` explicites** : les jointures sont déduites automatiquement par
  le compilateur à partir des clés étrangères (`foreign_keys`) du schéma (`SchemaMetadata`).
- **Notation uniforme des colonnes** : toujours `TABLE[colonne1, colonne2, ...]`, où
  l'ordre des colonnes entre crochets n'a pas d'importance (c'est un ensemble).
- Insensible à la casse sur les mots-clés (`AFFICHER` ≡ `afficher` ≡ `Afficher`).

---

## 2. Grammaire complète (EBNF)

```ebnf
programme            = script , { "UNION" , script } ;

script               = "AFFICHER" , [ "DISTINCT" ] , agregation_expr , "APPELÉ" , identifiant ,
                        { "," , agregation_expr , "APPELÉ" , identifiant } ,
                        [ regroupe_par_clause ] , [ si_clause ] , [ si_resultat_clause ] ,
                        [ periode_clause ] , [ trie_par_clause ] , [ top_clause ] ;

agregation_expr      = agregation , [ ("+"|"-"|"*"|"/") , (agregation | sous_requete | nombre) ] ;
agregation           = fonction , "(" , [ "DISTINCT" ] , expr_arith , ")" ;
fonction             = "TOTAL" | "MOYENNE" | "NOMBRE" | "MINIMUM" | "MAXIMUM" ;

expr_arith           = terme_arith , { ("+" | "-") , terme_arith } ;
terme_arith          = facteur_arith , { ("*" | "/" | "%") , facteur_arith } ;
facteur_arith        = colonne_ref | nombre | "(" , expr_arith , ")" ;

regroupe_par_clause  = "REGROUPE_PAR" , colonne_ref , { "," , colonne_ref } ;

si_clause            = "SI" , expr_logique ;
expr_logique         = terme_logique , { "||" , terme_logique } ;
terme_logique        = facteur_logique , { "&&" , facteur_logique } ;
facteur_logique      = "!" , "(" , expr_logique , ")" | condition | "(" , expr_logique , ")" ;
condition            = operande , comparateur , operande ;
operande             = expr_arith | valeur ;

si_resultat_clause       = "SI_RESULTAT" , expr_logique_resultat ;
expr_logique_resultat    = terme_logique_resultat , { "||" , terme_logique_resultat } ;
terme_logique_resultat   = facteur_logique_resultat , { "&&" , facteur_logique_resultat } ;
facteur_logique_resultat = "!" , "(" , expr_logique_resultat , ")"
                           | condition_resultat | "(" , expr_logique_resultat , ")" ;
condition_resultat   = operande_resultat , comparateur , [ "AU_MOINS_UN" ] , operande_resultat ;
operande_resultat    = resultat_ref | expr_arith | valeur | sous_requete ;

sous_requete         = "(" , "AFFICHER" , agregation_expr , "APPELÉ" , identifiant ,
                        { "," , agregation_expr , "APPELÉ" , identifiant } ,
                        [ regroupe_par_clause ] , [ si_clause ] , [ si_resultat_clause ] , ")" ;
(* max. 3 niveaux d'imbrication, vérifié en phase SEMANTIC *)

periode_clause       = "PERIODE" , colonne_ref , operateur_periode ;
operateur_periode    = "DERNIER" , unite_temps | "ENTRE" , valeur , "ET" , valeur ;
unite_temps          = "JOUR" | "MOIS" | "ANNEE" ;

comparateur          = "==" | "!=" | "<" | "<=" | ">" | ">=" ;

trie_par_clause      = "TRIE_PAR" , identifiant , [ "CROISSANT" | "DECROISSANT" ] ;
top_clause           = "TOP" , entier ;

colonne_ref          = nom_table , "[" , nom_colonne , { "," , nom_colonne } , "]" ;
resultat_ref         = identifiant , [ "[" , nom_colonne , "]" ] ;

nom_table            = identifiant ;
nom_colonne          = identifiant ;
identifiant          = lettre , { lettre | chiffre | "_" } ;  (* max 64 caractères, accents autorisés *)
valeur               = nombre | chaine ;
chaine               = '"' , { tout_caractere_sauf_guillemet } , '"' ;
nombre               = chiffre , { chiffre } , [ "." , chiffre , { chiffre } ] ;
entier               = chiffre , { chiffre } ;
commentaire          = "#" , { tout_caractere_sauf_fin_de_ligne } ;  (* ignoré par le lexer *)
```

---

## 3. Mots-clés du langage

| Rôle | Mot-clé |
|---|---|
| Introduire le calcul | `AFFICHER` |
| Éliminer les doublons | `DISTINCT` |
| Somme | `TOTAL` |
| Moyenne | `MOYENNE` |
| Compte | `NOMBRE` |
| Minimum | `MINIMUM` |
| Maximum | `MAXIMUM` |
| Nommer un résultat | `APPELÉ` |
| Regrouper | `REGROUPE_PAR` |
| Filtrer avant agrégation (≈ `WHERE`) | `SI` |
| Filtrer après agrégation (≈ `HAVING`) | `SI_RESULTAT` |
| Comparaison à une sous-requête multi-lignes (≈ `ANY`) | `AU_MOINS_UN` |
| Filtrer par période | `PERIODE` |
| Période relative | `DERNIER` |
| Bornes de période | `ENTRE` ... `ET` |
| Unités de temps | `JOUR`, `MOIS`, `ANNEE` |
| Trier | `TRIE_PAR` |
| Sens du tri | `CROISSANT`, `DECROISSANT` |
| Limiter | `TOP` |
| Combiner deux requêtes | `UNION` |

### Opérateurs

| Catégorie | Opérateurs |
|---|---|
| Comparaison | `==` `!=` `<` `<=` `>` `>=` |
| Logique | `&&` (ET) · `\|\|` (OU) · `!` (NON, uniquement sur `(...)`) |
| Arithmétique | `+` `-` `*` `/` `%` |

---

## 4. Notation des colonnes

```
TABLE[colonne]              une seule colonne
TABLE[colonne1, colonne2]   plusieurs colonnes — un ENSEMBLE, l'ordre n'a pas d'importance
```

`EMP[SAL, COMM]` et `EMP[COMM, SAL]` sont strictement équivalents.

### Agrégation multi-colonnes

Une fonction d'agrégation s'applique **colonne par colonne**, jamais combinée :

```
AFFICHER TOTAL(EMP[SAL, COMM]) APPELÉ totaux
```

produit deux résultats séparés, nommés automatiquement `totaux_sal` et `totaux_comm`.
Pour y accéder ensuite (ex. dans `SI_RESULTAT` ou `TRIE_PAR`), on utilise le nom de colonne
d'origine comme clé : `totaux[SAL]`, `totaux[COMM]` (jamais par index numérique).

---

## 5. Les clauses, une par une

### `AFFICHER` (obligatoire)

Le cœur du script : calcule un ou plusieurs résultats chiffrés.

```
AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale
AFFICHER TOTAL(EMP[SAL]) APPELÉ total, NOMBRE(EMP[EMPNO]) APPELÉ effectif
AFFICHER DISTINCT NOMBRE(EMP[DEPTNO]) APPELÉ nb_departements
AFFICHER NOMBRE(DISTINCT EMP[DEPTNO]) APPELÉ nb_departements_distincts
```

> `DISTINCT` après `AFFICHER` élimine les lignes dupliquées du résultat final complet.
> `DISTINCT` à l'intérieur d'une agrégation (`NOMBRE(DISTINCT ...)`) ne déduplique que
> pour ce calcul précis — ce sont deux mécanismes différents.

### `REGROUPE_PAR` (optionnel)

Découpe le résultat par catégorie (équivalent `GROUP BY`) :

```
AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale REGROUPE_PAR DEPT[DNAME]
```

### `SI` (optionnel) — filtre avant agrégation (≈ `WHERE`)

```
SI EMP[SAL] > 2000
SI EMP[SAL] > 2000 && DEPT[DNAME] != "SALES"
SI !(EMP[SAL] > 2000)
```

Priorité : `&&` avant `||` (comme en C). Le `!` ne s'applique qu'à une expression
entre parenthèses.

### `SI_RESULTAT` (optionnel) — filtre après agrégation (≈ `HAVING`)

```
SI_RESULTAT total_dept > 10000
SI_RESULTAT total_dept > (AFFICHER MOYENNE(EMP[SAL]) APPELÉ moy_globale)
```

Peut référencer une **sous-requête** (voir section 7).

### `PERIODE` (optionnel)

```
PERIODE VENTE[DATE_VENTE] DERNIER MOIS
PERIODE VENTE[DATE_VENTE] ENTRE "2026-11-01" ET "2026-11-30"
```

La colonne référencée doit être de type `DATE`/`DATETIME`.

### `TRIE_PAR` / `TOP` (optionnels)

```
TRIE_PAR masse_salariale DECROISSANT
TOP 5
```

`TRIE_PAR` doit toujours précéder `TOP` dans l'écriture du script.

### `UNION` (optionnel, au niveau du programme)

Combine deux scripts indépendants (même nombre de colonnes de résultat, types compatibles) :

```
AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ total_salaries
UNION
AFFICHER NOMBRE(CONTRACTUEL[ID]) APPELÉ total_salaries
```

---

## 6. Calculs arithmétiques (façon C)

Opérateurs `+ - * / %`, avec la même priorité qu'en C (`*`/`/`/`%` avant `+`/`-`),
utilisables dans une agrégation ou une condition :

```
AFFICHER TOTAL(EMP[SAL] - EMP[COMM]) APPELÉ profit_net
AFFICHER TOTAL(VENTE[PRIX] * VENTE[QUANTITE]) APPELÉ chiffre_affaires
```

Les ratios/pourcentages se calculent en divisant deux agrégations (éventuellement
une sous-requête scalaire comme dénominateur) :

```
AFFICHER TOTAL(EMP[SAL]) / (AFFICHER TOTAL(EMP[SAL])) APPELÉ part_salariale
REGROUPE_PAR DEPT[DNAME]
```

---

## 7. Sous-requêtes (imbrication)

Une sous-requête est un `AFFICHER` complet entre parenthèses, utilisable comme opérande
dans `SI_RESULTAT` :

```ebnf
sous_requete = "(" , "AFFICHER" , agregation_expr , "APPELÉ" , identifiant , ... , ")" ;
```

- **Scalaire** (sans `REGROUPE_PAR` interne) → une seule valeur → comparaison directe.
- **Multi-lignes** (avec `REGROUPE_PAR` interne) :
  - si le groupement interne correspond à un groupement externe commun → appariement
    automatique, comparaison groupe par groupe ;
  - sinon → le mot-clé `AU_MOINS_UN` est obligatoire (la condition doit être vraie pour
    au moins une ligne du résultat interne).
- Profondeur maximale : **3 niveaux** d'imbrication.

```
AFFICHER TOTAL(EMP[SAL]) APPELÉ total_dept REGROUPE_PAR DEPT[DNAME]
SI_RESULTAT total_dept > (AFFICHER MOYENNE(EMP[SAL]) APPELÉ moy_globale)
```

---

## 8. Règles sémantiques (phase SEMANTIC — après le parsing)

Numérotées pour référence facile depuis le code :

1. Mots-clés insensibles à la casse.
2. `TRIE_PAR` doit précéder `TOP`.
3. Tables non reliées par une clé étrangère (directe ou transitive) dans
   `REGROUPE_PAR`, `SI` ou `SI_RESULTAT` → erreur bloquante.
4. Ambiguïté de jointure (plusieurs arbres couvrants possibles sur le graphe de tables,
   2 tables ou plus) → erreur bloquante.
5. Existence des tables/colonnes référencées → erreur bloquante si inconnue.
6. Colonnes dans `TABLE[...]` forment un ensemble (ordre et doublons sans importance).
7. Agrégation multi-colonnes → résultat séparé par colonne (`alias_colonne`).
8. Comparaison colonne-à-colonne : types incompatibles → erreur bloquante ; types
   compatibles → avertissement (non bloquant) sur les valeurs manquantes.
9. Comparaison colonne-à-valeur : types incompatibles → erreur bloquante.
10. `SI_RESULTAT` ne référence que des alias définis dans le même `script`.
11. Sous-requête scalaire → comparaison directe ; sous-requête multi-lignes →
    appariement par groupe commun, sinon `AU_MOINS_UN` obligatoire.
12. `DISTINCT` (après `AFFICHER`) → élimine les lignes dupliquées du résultat final
    complet (toutes colonnes confondues).
13. `UNION` combine deux `script` indépendants (aucune portée partagée) → exige le
    même nombre de colonnes de résultat, avec des types compatibles.
14. Toute colonne utilisée dans une expression arithmétique doit être numérique →
    sinon erreur bloquante.
15. Division par un littéral `0` dans une expression arithmétique → erreur bloquante
    détectée statiquement.
16. La colonne référencée dans `PERIODE` doit être de type `DATE`/`DATETIME` → sinon
    erreur bloquante.
17. Profondeur d'imbrication des sous-requêtes limitée à 3 niveaux → au-delà, erreur
    bloquante.
18. `NOMBRE(DISTINCT ...)` élimine les doublons uniquement pour ce calcul précis
    (local à l'agrégation, différent de la règle 12).
19. Identifiants : 64 caractères maximum, lettres accentuées françaises autorisées ;
    `# ...` démarre un commentaire ignoré dès le lexer.

---

## 9. Hors périmètre (connu, assumé)

Ce DSL ne cherche pas à tout couvrir (aucun langage de requête ne le fait). Restent
hors périmètre, à anticiper côté `nl2script` (qui doit refuser proprement une question
qui sortirait de ce cadre plutôt que de générer un script invalide) :

- Plus de 3 niveaux d'imbrication de sous-requêtes.
- Jointures impliquant des relations n-aires complexes non réductibles à un graphe
  de clés étrangères simple.
- Fonctions scalaires avancées (texte, date autres que `PERIODE`, mathématiques
  au-delà de `+ - * / %`).

---

## 10. Exemple complet (toutes les clauses)

```
AFFICHER DISTINCT TOTAL(EMP[SAL]) APPELÉ total_dept REGROUPE_PAR DEPT[DNAME]
SI EMP[SAL] > 0
SI_RESULTAT total_dept > (AFFICHER MOYENNE(EMP[SAL]) APPELÉ moy_globale)
TRIE_PAR total_dept DECROISSANT
TOP 5

UNION

AFFICHER NOMBRE(CONTRACTUEL[ID]) APPELÉ nb_contractuels
```

## 11. Exemples simples (compatibles avec les mocks existants)

```
AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale REGROUPE_PAR DEPT[DNAME]

AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ nb_employes
```
