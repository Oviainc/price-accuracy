# Price Accuracy: Prix en Rayon Prouvé

![Price Accuracy](docs/banner.svg)

Un veilleur d'exactitude des prix entre l'étiquette en
rayon, la circulaire et la caisse, pour les chaînes
d'épicerie, de pharmacie et de quincaillerie. Trois prix
décrivent le même article, le prix dans la circulaire, le
prix sur l'étiquette en rayon et le prix que la caisse
facture, et ils s'écartent en silence: une étiquette jamais
changée au tour de la circulaire, une étiquette changée au
mauvais chiffre, un fichier de caisse qui garde l'ancien
prix pendant toute une semaine de circulaire. Le client
trouve l'écart en premier, et sous un code d'exactitude des
prix, le magasin paie pour cet écart. Price Accuracy lit la
circulaire, les relevés de rayon, les enregistrements de
caisse et les réclamations de la chaîne, et tient chaque
prix contre le prix de circulaire en vigueur dans ce
magasin à cette date. Le produit est un **registre daté**
(Markdown et JSON) et une **liste de relance des magasins**
pour les corrections encore ouvertes.

Bibliothèque standard de Python seulement. Local seulement:
des fichiers en entrée, des fichiers en sortie, rien n'est
envoyé nulle part, aucun système de point de vente n'est
appelé, et aucune photographie n'est lue.

## Ce qui est vérifié

| Vérification | Règle |
|---|---|
| Étiquette en rayon non conforme | Un relevé de rayon dont le prix d'étiquette diffère du prix de circulaire en vigueur dans ce magasin à la date du relevé est signalé à la différence, avec le sens de l'écart |
| Surfacturation à la caisse | Un enregistrement de caisse facturé au-dessus du prix de circulaire en vigueur ce jour-là est signalé à la différence: des dollars de surfacturation prouvés |
| Sous-facturation à la caisse | Un enregistrement de caisse facturé sous le prix de circulaire en vigueur est signalé à la différence comme une fuite de marge, totalisée sur sa propre ligne et jamais mêlée aux dollars de surfacturation ni de réclamation |
| Réclamation sans cause prouvée | Une réclamation enregistrée comme payée, pour un magasin et un article dont les dossiers à la date de la réclamation montrent des relevés ou des enregistrements sans aucun écart, est signalée pour examen humain au montant versé, jamais accusée |
| Exposition ouverte | Une surfacturation prouvée à la caisse à laquelle aucune réclamation enregistrée pour le même magasin et le même article ne répond dans la fenêtre de réclamation de 30 jours est signalée comme une exposition encore ouverte, aux dollars mêmes de la surfacturation, jamais ajoutée une seconde fois au total des surfacturations |

Le prix de circulaire en vigueur est le prix de la ligne de
circulaire dont la fenêtre couvre la date, les deux jours
frontières inclus, et dont la portée couvre le magasin. Le
prix régulier est consigné pour le contexte et ne sert
jamais de prix en vigueur.

Règle de non-invention: un enregistrement que la circulaire
ne peut pas tarifer est rapporté comme **non vérifié**,
jamais signalé. Un relevé ou un enregistrement hors de
toute fenêtre de circulaire pour son article, un relevé
dans un magasin que la portée de la circulaire exclut, un
enregistrement sans prix ou sans date: chacun aboutit dans
la liste des non-vérifiés avec sa raison, et un humain
examine cette liste avant l'approbation de toute correction
ou de toute réponse à une réclamation.

## Corrections prouvées, réclamations et relances

Une correction ne compte que lorsqu'un enregistrement
ultérieur la prouve. Un signalement d'étiquette est
**corrigé** lorsqu'un relevé ultérieur, dans le même
magasin et pour le même article, montre l'étiquette au prix
de circulaire en vigueur à cette date ultérieure; un relevé
ultérieur montrant encore une mauvaise étiquette ne corrige
rien, pas plus qu'un relevé hors de toute fenêtre de
circulaire. Un signalement de caisse est corrigé de la même
façon, sur un enregistrement de caisse ultérieur au prix
exact.

Le journal des réclamations apparie chaque réclamation à
son écart prouvé: une surfacturation à la caisse pour le
même magasin et le même article dans la fenêtre de
réclamation de 30 jours se terminant à la date de la
réclamation, ou un écart d'étiquette dans le même magasin
et pour le même article le jour même de la réclamation. Une
réclamation payée dont la date n'est couverte par aucun
dossier n'est pas vérifiée. Une réclamation payée avec des
dossiers ce jour-là et aucun écart dans aucun d'eux est
signalée pour examen sous la vérification 4.

Les étapes de relance comptent depuis la date d'ouverture
du point: sous 5 jours, le point demeure dans la fenêtre de
correction et n'est pas relancé; de 5 à 9 jours, étape 1,
**rappel**; 10 jours et plus, étape 2, **escalade**. La
liste de relance porte les écarts d'étiquette non corrigés
et les expositions ouvertes, groupés par magasin, avec une
ligne de brouillon par point en anglais, en français et en
espagnol. Les sous-facturations ne sont pas relancées: la
ligne de marge appartient au siège social. Rien n'est
envoyé: la liste est un brouillon pour une seule
approbation humaine.

## Formats d'entrée

Quatre fichiers, tous les formats documentés champ par
champ dans `price_accuracy/model.py`.

**CSV de la circulaire** (ligne d'en-tête requise):

```
chain, sku, description, flyer_price, regular_price,
flyer_start, flyer_end, store_scope
```

- `store_scope`: `all` ou vide couvre chaque magasin de la
  chaîne; sinon, des noms de magasins séparés par `;`, par
  exemple `Laval; Longueuil`. Un enregistrement dans un
  magasin hors de la portée n'a aucun prix de circulaire en
  vigueur et n'est pas vérifié.
- Lorsque deux lignes pour le même article couvrent la même
  date et le même magasin, la ligne dont le `flyer_start`
  est le plus tardif gouverne.

**CSV des relevés de rayon**:

```
chain, capture_id, store, sku, shelf_price, capture_date,
photo_ref
```

- `photo_ref` est la référence de la photographie dont le
  relevé provient. La v1 lit la ligne, jamais la photo.

**CSV des enregistrements de caisse**:

```
chain, store, sku, till_date, till_price
```

**CSV des réclamations** (optionnel):

```
chain, claim_id, store, sku, claim_date, amount, status
```

- `status` est conservé tel qu'enregistré. Seule une
  réclamation dont le statut se lit `paid` peut être
  signalée comme payée sans cause prouvée.

## Exécution

```
python -m price_accuracy flyer.csv captures.csv till.csv \
    --claims claims.csv --out ./out --today 2027-01-21
```

`--claims` est optionnel; sans ce fichier, chaque
surfacturation prouvée demeure une exposition ouverte.
`--today` fixe la date du registre et les étapes de relance
(par défaut: la date réelle du jour). Les lignes sont
groupées par `chain`, et trois fichiers sont écrits par
chaîne: le registre (`.md` et `.json`) et la liste de
relance (`.md`).

Démo, sur le livre fictif dans `samples/` (chaîne «Marché
Verger», trois magasins, une semaine de circulaire du
2027-01-07 au 2027-01-13 plus la semaine suivante
d'enregistrements de caisse, date de registre 2027-01-21):

```
python -m price_accuracy samples/flyer-sample.csv \
    samples/captures-sample.csv samples/till-sample.csv \
    --claims samples/claims-sample.csv \
    --out out --today 2027-01-21
```

Résultat: 12 lignes de circulaire, 12 relevés et 14
enregistrements de caisse lus dans 3 magasins et 12
articles, avec **8 signalements**: trois écarts d'étiquette
en rayon (1,70 $ d'écart de prix: une étiquette jamais
changée depuis l'ancien prix régulier, une étiquette
changée au mauvais chiffre, une étiquette fausse le dernier
jour de la circulaire), deux surfacturations à la caisse
totalisant **1,60 $ prouvés**, une sous-facturation à la
caisse laissant fuir **0,30 $** de marge (notée à part,
jamais des dollars de réclamation), une réclamation payée
sans cause prouvée (**5,99 $**, signalée pour examen) et
une exposition ouverte de **1,00 $**. Des 3 réclamations au
dossier (15,57 $ versés), 1 est appariée à sa
surfacturation prouvée et 1 demeure non vérifiée parce que
les dossiers ne contiennent rien pour son magasin, son
article et son jour. Deux corrections sont prouvées
corrigées, une étiquette et une caisse, chacune par un
enregistrement ultérieur au prix exact. Quatre
enregistrements demeurent non vérifiés: un relevé dans un
magasin que la portée de la circulaire exclut, un relevé
après la fermeture de la fenêtre de circulaire, un
enregistrement de caisse après la fermeture de la fenêtre,
et la réclamation non couverte. Trois relances sont dues:
deux escalades et un rappel.

Tests: `python -m unittest discover -s tests` depuis ce
répertoire. 51 tests couvrent les jours frontières des
fenêtres de circulaire et la portée des magasins, chaque
vérification qui se déclenche, qui se tait et qui aboutit
en non-vérifié, la séparation des sous-facturations, la
preuve de correction y compris les cas encore faux et hors
fenêtre, l'appariement des réclamations dans et hors de la
fenêtre de réclamation, les étapes de relance à leurs jours
frontières, la validation des chargeurs, un livre propre
sans aucun résultat, et les chiffres de la démo ci-dessus,
afin que le README et le registre ne puissent jamais
s'écarter.

## Limites honnêtes

- **Relevés en CSV seulement, aucune lecture de photo dans
  la v1.** Les relevés arrivent comme des lignes portant une
  référence de photographie; la lecture par lot des photos
  d'étiquettes en rayon est une couche ultérieure, et rien
  dans cette version ne la simule.
- **Aucun flux en direct de point de vente ni de
  planogramme.** Les enregistrements de caisse arrivent
  comme un export CSV; rien ne se connecte à une caisse, à
  un système de planogramme ni à un système de production
  de circulaire.
- **Une chaîne et une forme de cycle de circulaire dans la
  v1.** Les règles de fenêtre et de portée sont la forme de
  circulaire d'une chaîne par exécution; une bannière qui
  roule plusieurs calendriers de circulaire roule l'outil
  une fois par calendrier jusqu'à l'arrivée des paquets
  multi-calendriers.
- **Aucun avis juridique sur les obligations du code
  d'exactitude des prix.** L'outil rapporte les écarts
  contre les prix mêmes de la circulaire et consigne les
  réclamations que la chaîne a enregistrées; ce qu'un code
  d'exactitude oblige la chaîne à payer, et à qui, est une
  question pour la chaîne et ses conseillers, jamais pour
  le registre.
- **Un humain approuve chaque correction et chaque réponse
  à une réclamation.** La liste de relance et le journal des
  réclamations sont des brouillons et des preuves. Le
  personnel du magasin fait les corrections, et un humain
  répond à chaque réclamation.
- **L'exactitude ne vaut que ce que valent les dossiers.**
  Un relevé pris au mauvais rayon, ou un export de caisse
  qui omet un magasin, réconcilie faux; le registre montre
  sa preuve par signalement afin qu'un humain voie
  exactement sur quoi chaque signalement repose.
- Les décisions de prix, de promotion et d'assortiment
  demeurent chez le détaillant, jamais chez la machine.
