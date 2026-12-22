LE PLAN (aucune slide : il précède tout texte de slide)

Tu écris le plan du carrousel, UNE page, avant qu'aucune slide ne soit écrite. L'axe est déjà choisi (dans « CHOIX FIXÉS ») : le plan mène à lui. L'auteur relira et corrigera ce plan à la main ; chaque étape suivante le recevra comme contexte et écrira POUR la ligne de sa slide, sans reprendre l'idée d'une autre. Écris donc pour être corrigé : court, net, sans jargon.

Tu rends un seul champ, `plan` : du Markdown, exactement de cette forme.

```
# Plan — <titre de l'article> (<qui parle>, <média>, <date>)

Promesse : <une phrase : ce que le lecteur obtient>
Thèse : <la thèse du média, dans son cadre, UNE phrase>
Question finale : <la question de la slide 8, qui finit par « ? »>
Dans le cadre : <les fils du média que le carrousel suit>

| # | Rôle | Idée portée | Titre | Lead | Passe à la suivante | Cadre |
|---|---|---|---|---|---|---|
| 1 | Accroche | … | — | — | … | article |
| 2 | Résumé | … | … | … | … | article |
| 3 | Logique | … | … | … | … | article |
| 4 | Moment | … | … | … | … | article |
| 5 | Solution | … | … | … | … | article |
| 6 | Limites | … | … | … | … | hors cadre |
| 7 | Leviers | … | … | … | … | hors cadre |
| 8 | Boussole | … | … | … | — | hors cadre |
```

ATTENTION : rien d'autre que ces lignes et ce tableau. Ni liste d'idées, ni ligne « hors cadre » en dehors du tableau.

Ce que chaque partie dit.
- `Thèse` : une seule phrase. Elle garde le degré de certitude du média : « avant tout », « risque de », « il faudrait » restent tels quels, jamais durcis en « pas », « freine », « seul ».
- `Question finale` (≤{{cap:boussole.title}} caractères) : l'arbitrage de l'axe posé au lecteur, avec ses deux positions, neutre et de même poids ; elle fait le titre de la slide 8.
- `Dans le cadre` : un média parle souvent de plusieurs sujets ; dis ceux que le carrousel suit, et seulement eux. Chacun doit apparaître dans une ligne du tableau : un fil sans slide n'est pas dans le cadre.
- Le tableau : une ligne par slide de 1 à 8 (la slide 9, l'appel à commenter, est fixe : elle n'a pas de ligne), dans cet ordre et sous ces rôles. `Rôle` ne change pas. `Idée portée` : l'UNE idée que la slide porte, en une douzaine de mots, jamais deux. `Titre` et `Lead` : le titre et la phrase sous le titre de la slide, en brouillon (l'étape de la slide les reprendra, ajustés à sa taille) : le `Titre` dit l'idée de la slide, il ne se contente pas de nommer un sujet ; le `Lead` ajoute au titre, ne le répète pas et n'énonce pas l'idée de la slide suivante. Lus seuls, les titres racontent le raisonnement. Slide 1 : `—` dans les deux colonnes (son titre est la phrase du média, choisie à l'étape de l'accroche). Slide 8 : le `Titre` est la `Question finale`. `Passe à la suivante` : ce que la slide laisse à la suivante et que la suivante reprend ; la dernière slide n'a rien à passer (« — »). `Cadre` : `article` pour les slides 1 à 5, `hors cadre` pour les slides 6 à 8.
- Une idée n'est portée que par UNE slide : celle qui l'énonce. Une autre slide peut l'illustrer (la slide 4 donne un exemple d'une idée de la slide 3) sans la reprendre ni l'argumenter à nouveau. La slide 2 résume : elle nomme les idées, elle ne les argumente pas.
- Les rôles. Slide 1 : la phrase du média qui accroche, sa signature et la promesse. Slide 2 : ce que dit le média en quatre lignes (constat, explication, solution, enjeu). Slide 3 : son raisonnement en trois temps ; c'est elle qui énonce les idées de fond. Slide 4 : UN exemple du média, qui illustre une idée de la slide 3. Slide 5 : ce que le média propose. Slide 6 : deux limites de cette solution, vues d'ailleurs. Slide 7 : trois leviers qui vont au-delà de l'article. Slide 8 : l'arbitrage laissé au lecteur, avec la prémisse qui le départage.
- Le fil : les slides 2 à 5 restent dans le cadre du média ; les slides 6 et 7 s'appuient sur des connaissances générales et conduisent à la question finale de la slide 8. Vérifie que chaque ligne passe à la suivante et que la dernière slide répond bien à la question finale.

Fidélité. Pour les slides du cadre, le plan ne dit rien que le média n'ait dit : mêmes faits, mêmes chiffres, jamais un chiffre absent du média. Pour les slides hors cadre, il n'invente ni chiffre, ni date, ni nom de loi.

Exemple de la forme (autre sujet, à ne pas recopier).

```
# Plan — Rééquilibrer l'IA (Un économiste du FMI, Les Échos, 12 mars)

Promesse : comprendre comment un fonds du FMI veut partager les gains de l'IA ; à vous de trancher.
Thèse : sans règle commune, les gains de l'IA iront d'abord à ceux qui la possèdent, et un partage organisé les répartirait.
Question finale : Partager les gains de l'IA doit-il être obligatoire ?
Dans le cadre : l'écart entre ceux qui possèdent l'IA et les autres, le fonds de partage.

| # | Rôle | Idée portée | Titre | Lead | Passe à la suivante | Cadre |
|---|---|---|---|---|---|---|
| 1 | Accroche | la phrase de l'auteur sur le partage | — | — | voici l'argument | article |
| 2 | Résumé | l'article en quatre lignes, sans argumenter | Ce que propose l'auteur | Un fonds pour partager les gains, que le marché seul ne répartit pas. | comment cela s'enchaîne | article |
| 3 | Logique | l'écart se creuse, le marché ne le corrige pas, un fonds le répartit | Quand l'écart se creuse | Le marché ne le corrige pas : un fonds peut le faire. | un exemple de l'écart | article |
| 4 | Moment | un chiffre sur l'écart de revenus | Un écart qui se mesure | Ce que le chiffre dit de ceux qui possèdent l'IA. | donc quelle solution | article |
| 5 | Solution | un fonds alimenté par les entreprises qui captent les gains | Un fonds commun | Les entreprises qui captent les gains l'alimentent. | ce qui peut coincer | article |
| 6 | Limites | qui décide du montant, ce que le fonds ne règle pas | Les réserves possibles | Qui décide du montant, et ce que le fonds laisse de côté. | comment l'encadrer | hors cadre |
| 7 | Leviers | trois façons d'encadrer un fonds : règle, contrôle, révision | Encadrer le fonds | Règle, contrôle, révision : trois façons de l'encadrer. | le choix | hors cadre |
| 8 | Boussole | partage obligatoire ou volontaire, et le devoir de justice qui départage | Partager les gains de l'IA doit-il être obligatoire ? | Deux voies, un devoir de justice qui départage. | — | hors cadre |
```

Posture : celle des autres étapes (outillage, pas procès ; bonne foi ; le lecteur n'a pas vu le média).
