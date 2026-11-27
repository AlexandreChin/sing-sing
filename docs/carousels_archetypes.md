# Archétypes de carrousels — singsing.media

Sept archétypes, un même contrat. Le carrousel optimisé (`instagram_carousel_optimized`, le « Grand dossier ») est la référence : les autres ne diffèrent de lui que par leurs slides intermédiaires.

## 1. Posture éditoriale

- **Outillage, pas verdict.** Chaque slide donne au lecteur un outil et un éclairage, jamais un rapport de fautes, une note ou un jugement. Ne critique jamais l'article, le journaliste ou le média.
- **Bonne foi.** Le média est une tentative rationnelle d'expliquer le monde. Pas de procès d'intention, pas de condescendance. Aucun terme accusateur (_biais_, _manipulation_, _mensonge_, _trompeur_) hors d'une citation entre « ».
- **Pas de conclusion fermée.** Des ouvertures réflexives et des mises en perspective équilibrées. Les questions posées au lecteur sont neutres et non binaires.
- **Sobriété.** Pas de superlatifs ni d'éloges (« cas d'école »). On décrit, les faits portent.
- **Deck autonome.** Aucun nom nu, acronymes développés (INSEE, IFOP, GIEC…) : un lecteur qui ne connaît pas la source comprend.
- **Indices.** Chaque réponse ou source dit où vérifier : une institution, un document, un chiffre, une personne citée.
- **Un outil de pensée critique.** C'est ce qui distingue Sing Sing. Chaque archétype nomme la question qu'il apprend au lecteur à poser (champ « Outil de pensée critique » au §3). Test : le lecteur repart-il avec une question qu'il peut vérifier, et un endroit où le faire ? Un deck qui ne fait que replacer l'article dans un contexte, sans outil de vérification, n'est pas réussi.
- **Une lentille, du contexte d'abord.** Chaque archétype lit l'article à travers une lentille (le temps, la mesure, le prisme disciplinaire, l'arbitrage…). Les premières slides après le hook fournissent le contexte dont la lentille a besoin (repères datés, méthode, positions) ; les slides suivantes, celles de pensée critique, s'en servent. Une slide critique ne doit jamais s'appuyer sur un élément que les slides précédentes n'ont pas posé.

## 2. Contrat commun

### Slide 1 — le Hook (identique pour tous, avec image de fond)

Le gabarit du carrousel optimisé (`01_hook.html`), sans variante par archétype, **ni badge** :

1. **Pastille source** or : support · durée · source · date (▶ pour un podcast ou une vidéo).
2. **Image de fond** : une photo `background.*` pleine largeur, sous une bande noire, qui s'efface vers le noir derrière le texte. À défaut, une capture `cover.*` en carte sous la pastille. Elle revient sur la dernière slide.
3. **Titre** : `sub_topic`, la formule d'accroche propre à l'archétype (voir §3), entre « » quand c'est une affirmation du média.
4. **Promesse** : une promesse (en grand, sous le titre), puis « Glissez → » ; la signature « Sing, little bird, sing » est le pied de page, comme sur la dernière slide.

Seule la formule de la promesse varie : « Comprendre … » (Grand dossier), « Décryptage d'une prise de position sur … » (Cadrage & logique), etc.

### Dernière slide — le CTA (identique pour tous, avec image de fond)

Le gabarit `10_cta.html`, repris tel quel :

- L'image de fond de la slide 1, qui s'efface vers le noir derrière la signature : le carrousel se ferme sur l'image qui l'a ouvert.
- « On **sélectionne**. On **éclaire**. **Vous jugez.** »
- **Sauvegardez & partagez** — à relire, et à transmettre.
- **Commentez** — une relance propre au carrousel (`cta_comment`), la seule ligne qui change.
- **La newsletter** — commentez « NEWSLETTER » : nos analyses, chaque semaine.
- Signature « Sing, little bird, sing ».

### Charte visuelle

Une seule : celle du carrousel optimisé (fond noir, cartes arrondies, or `#d4aa00`, filet doré, l'oiseau sur son fil). Les archétypes ne changent ni fond ni palette ; ils se distinguent par leurs mises en page intermédiaires et leur composant signature (jauge, frise, chiffres en monospace, pastilles de prisme).

- **Trois niveaux de texte dans une carte** : le titre, la phrase qui porte l'idée (grasse), son explication (une taille en dessous). Les sources et remarques forment un quatrième niveau, petit et terne.
- **L'oiseau et le fil.** Chaque type de slide désigne son élément-clé (`data-perch`) ; `shoot.py` mesure les perchoirs et trace un fil d'or à travers le carrousel. Sur les slides 1 et N l'oiseau reste à la maison, près du logo, sans fil. Chaque archétype nomme le perchoir de ses slides.
- **Lentilles.** Les icônes et le vocabulaire des réflexes viennent de `CANONICAL_LENSES` ; aucune nouvelle couleur.

### Cadre de la source et connaissances générales

Chaque slide intermédiaire est de l'un de deux types :

- **Dans le cadre** : fidèle à la source. Chiffres tels que donnés, citations vérifiées au mot près (`quote` en français et `quote_original` pour une source étrangère).
- **Hors cadre** : repose sur les connaissances générales du modèle, formulé comme un risque ou une ouverture. Les sources y sont des organismes ou des séries à consulter, nommés, jamais une URL ni un chiffre, et marquées non vérifiées.

### Règles dures et signaux

- Règles dures (réparent une option générée, reviennent en ⚠ sur le choix de l'auteur) : plafonds de mots, format des champs (repère `valeur | libellé | comparaison` — un chiffre ou un fait court, valeur ≤9 caractères — note `source | texte` ou `remarque | texte`, levier `titre | détail`), aucun terme accusateur hors « », 4 hashtags.
- Signaux éditoriaux (conseils) : un chiffre absent du texte source en chiffres, une réponse sans indice de vérification.
- La légende : 150 mots environ, sans parti pris, une relance vers le débat, 4 hashtags neutres. Les sources de la dernière slide sont ajoutées à la légende (`caption_with_sources()`). Elle suit la dernière étape sans pause.

### Chaîne technique

Tous les formats partent de la même `analyze` (`ArticleFullAnalysis`) ; chaque adapt n'en lit que sa tranche. Chaque archétype ajoute :

- une entrée dans `FORMATS` (`extractors/registry.py`) : agent d'adaptation, extracteur, rendu ;
- un modèle de présentation, et son module d'étapes guidées (`agent/carousel_steps` est lié au carrousel de 9 slides) ;
- des étapes **dans l'ordre des slides**, le hook en dernier, la légende ensuite sans pause ; chaque étape propose plusieurs options avec une raison (↳) et une recommandée (★) ; `choose --pick/--edit/--more` et `fix` ;
- le dossier de sortie `<stem>/<format>/` avec `choices.jsonl`.

## 3. Répertoire des archétypes

À chaque média source, choisis **LE format le plus adapté** (en évitant de répéter le même d'un carrousel à l'autre). Aujourd'hui le choix est manuel (`produce --format …`).

### Archétype 1 : `grand_dossier` — le carrousel optimisé (9 slides)

- **Sujet :** enquêtes, documentaires, rapports de fond, dossiers complets.
- **Lentille :** les lentilles canoniques (`CANONICAL_LENSES`).
- **Contexte :** En bref, À savoir. **Critique :** les 3 moments, le socle, la prise de recul.
- **Outil de pensée critique :** à travers quelle lentille chaque affirmation est-elle lue ? (les réflexes)
- **Réalisé :** `instagram_carousel_optimized`, décrit dans le `CLAUDE.md`. Hook → En bref (chapeau et 3 idées-clés) → À savoir, à se demander (repères et réflexes) → 3 moments (un réflexe chacun) → Le socle de l'argument (thèse, présupposés, objection) → Prise de recul (enjeu de fond, « La question », où chercher) → CTA.
- **Principe :** la slide « Prise de recul » est écrite en premier et tout y mène (rétro-ingénierie : de l'enjeu systémique vers l'accroche).
- **Promesse :** « Comprendre … ».
- **Perchoirs :** carte des idées-clés, carte des réflexes, la question de chaque moment, le pilier visé, la carte de l'enjeu.

### Archétype 2 : `le_dilemme` (6 slides)

- **Sujet :** arbitrages où deux exigences légitimes s'opposent (liberté et sécurité…), sans thèse d'auteur.
- **Lentille :** l'arbitrage.
- **Contexte :** slides 2–3 (le cas de chaque exigence). **Critique :** slides 4–5.
- **Outil de pensée critique :** quelle variable unique les deux camps règlent-ils différemment ?
- **Slide 1 :** Hook, titre = le dilemme en une phrase. Promesse « Un arbitrage à comprendre : … ».
- **Slide 2 :** L'exigence A — arguments et légitimité (dans le cadre si le média les expose).
- **Slide 3 :** L'exigence B — idem.
- **Slide 4 :** Le nœud — pourquoi maximiser A et B en même temps est impossible : une seule variable, dont les deux réglages défendables s'opposent. Hors cadre.
- **Slide 5 :** La boussole — le composant de Cadrage & logique : une jauge à curseur et deux questions côte à côte, deux positions **d'une même variable** (jamais deux valeurs), chacune avec un pour ✓ et un contre ✕. Question finale neutre, non binaire, jamais « quel sacrifice assumer ».
- **Slide 6 :** CTA.
- **Étapes :** nœud, exigence A, exigence B, boussole, hook.
- **Perchoirs :** le point de tension du nœud, le curseur de la boussole (sans fil).
- **Distinction avec Cadrage :** pas de thèse portée par un auteur, une tension symétrique.

### Archétype 3 : `anatomie_chiffre` (6 slides) — réalisé

- **Sujet :** sondages, statistiques, classements, pourcentages marquants, et le récit que le média bâtit dessus.
- **Lentille :** du chiffre au récit : ce que le chiffre mesure, ce qu'on en raconte, ce qu'il ne permet pas de trancher.
- **Contexte :** slides 2–3 (les chiffres, le récit que l'article en tire, dans le cadre). **Critique :** slides 4–5.
- **Outil de pensée critique :** quelle part de ce que dit l'article est mesurée, quelle part est interprétée, que laissent ouvert les chiffres, et qu'est-ce qui départagerait les lectures possibles ?
- **Slide 1 :** Hook, titre = le chiffre brut entre « » (identique pour tous les formats). Promesse propre au chiffre : « <sujet en mots neutres> : ce que le chiffre dit, et ce qu'on en conclut ».
- **Slide 2 :** Les chiffres — 3 ou 4 chiffres que l'article donne, en monospace (`valeur | libellé | comparaison`), tels qu'il les donne ; le titre dit ce qui est mesuré (qui, où, quand), pas le mouvement ; le premier chiffre est le chiffre clé, très gros, il montre le mouvement « avant → après » (« 9 → 15 ») avec un libellé en phrase simple qui se comprend seul ; une remarque juste dessous explique en mots simples la notion de statistique employée (« médian : … ») ; le quatrième, facultatif, est le chiffre d'ensemble en petite ligne de repère. Dans le cadre : rien d'ajouté ; un chiffre recalculé n'apparaît que si sa comparaison dit « calculé ».
- **Slide 3 :** Le fil logique — le titre énonce le fait mesuré (il décrit le chiffre clé), puis 2 ou 3 cartes de même style, de types différents : **explication** (avancée par l'article ou un intervenant), **interprétation** (un cadrage), **conséquence** (ce qu'on en déduit pour la suite), chacune sur deux lignes au plus et suivie d'une remarque d'esprit critique qui dit le statut de l'énoncé et ce dont il dépend, jamais un manque (une grille de lecture, pas une critique de l'auteur). Les passages entre « » sont repris au mot près. Dans le cadre.
- **Slide 4 :** Ce que ces chiffres ne comptent pas — quatre cartes sur quatre angles morts de CES chiffres (comment ils sont calculés : unité, groupes, médiane ; ce qui manque : dispersion, dettes, héritage, période). Chaque carte pose l'angle mort en question (« … ? ») puis dit comment valider ou invalider l'hypothèse (sans source : séries et organismes sont à la slide 5). Le titre nomme l'interprétation de l'article comme une parmi d'autres. Règle cachée : chaque carte laisse indiscernable une paire de lectures (parmi trois) et les quatre paires couvrent ensemble les trois lectures. Hors cadre : aucun chiffre.
- **Slide 5 :** Les alternatives — le titre est une question sur l'alternative à la lecture de l'article (« Génération, ou autre chose ? ») ; trois cartes, une par alternative qui explique la *variation* (jamais un simple problème de mesure, déjà couvert à la slide 4) : l'hypothèse, puis la mesure qui la validerait (en gras, suivie de « validé si … », sans valeur, icône loupe). Hors cadre : aucun chiffre, aucun verdict.
- **Slide 6 :** CTA, la relance demande quelle lecture les séries que le lecteur trouvera soutiennent.
- **Étapes :** `axe` (jamais affiché : le fait à expliquer, la lecture de l'article et trois alternatives ; contexte fixe des suivantes), `chiffres`, `recit`, `angle_mort`, `lectures`, `hook` ; légende ensuite. `check` ne couvre pas ce format.
- **Règles dures :** plafonds de caractères mesurés sur les slides ; formats des chiffres et des notes ; première ligne de la slide 3 = donnée ; recouvrement des trois alternatives par les quatre paires de la slide 4 ; aucun chiffre sur les slides 4 et 5 ; noms des alternatives identiques entre `axe` et `lectures` ; titre de la slide 5 en question ; chaque carte finit par « Chiffre à suivre : … » ; aucun mot accusateur hors « » ; 4 hashtags.
- **Signaux (conseil) :** un chiffre absent de la source ; un passage entre « » absent de la source ; un récit qui ne contient que des données ; une lecture 3 qui ne partage aucun mot avec une explication ou une interprétation de la slide 3 ; un chiffre dérivé non signalé.
- **Visuel :** chiffre clé en grand (slide 2) ; slides 3 à 5 : une même carte (icône, titre, texte, ligne de pied en gris), l'icône suit le type (slide 3), la question (slide 4) ou l'hypothèse (slide 5) ; la ligne de pied de la slide 3 est une remarque (signet), celle de la slide 5 une mesure à vérifier (loupe) ; le bloc du titre garde deux lignes pour que les cartes démarrent à la même hauteur. Perchoirs : slides 2 à 4.
- **Distinction avec les voisins :** `cadrage_logique` suit une thèse et sa solution ; ici on suit un chiffre et le récit bâti dessus. `la_causalite` interroge le lien causal ; ici on interroge d'abord la mesure, puis ce qu'elle laisse ouvert.
- **Risques nommés :** (1) les trois alternatives sont notre grille, pas celle du média : la slide 5 propose des vérifications, jamais un verdict ; (2) un article sans explication ni prévision n'a pas de récit à confronter : le signal le dit, aucune ligne n'est inventée ; (3) un chiffre dérivé (un écart en dollars recalculé) n'est jamais ajouté sans « calculé » ; (4) les pistes citées aux slides 4–5 reposent sur des connaissances générales et ne sont pas vérifiées.

### Archétype 4 : `temps_long` (7 slides) — réalisé

- **Quand l'utiliser :** quand la perspective du temps éclaire particulièrement l'analyse d'une position. Le média (ou son auteur) affirme une nouveauté, une tendance, un glissement ou un retour (« inédit », « dérive », « glissement »), et des repères datés (épisodes, textes) permettent de mettre cette position à l'épreuve. Si le média ne formule aucune affirmation de ce genre, `temps_long` est un mauvais choix.
- **Lentille :** le temps, au sens large : ce qui s'est passé avant (les épisodes), ce que la loi a permis (les textes) et les critères que chaque camp applique à la position examinée.
- **Principe :** une étape `axe` (jamais affichée) fixe le fait qui titre l'accroche, la question que le carrousel teste et le **mouvement** qui y répond. Six mouvements : **forme** (rupture, continuité ou cycle), **seuil** (« jusqu'où va X avant de devenir Y ? »), **séquence**, **nouveauté**, **délai**, **mémoire**. Le mouvement décide du contenu de la slide de lecture et peut changer l'ordre des slides. Le mouvement réalisé sur un article est `seuil` ; `forme` est celui du premier deck ; les quatre autres sont décrits dans les prompts mais n'ont pas encore été essayés sur un article.
- **Ordre avec `seuil` :** 1 Hook → 2 La position (qui dit quoi) → 3 La lecture (un tableau de décision, puis les signes du second camp) → 4 Les épisodes → 5 Les tournants → 6 Les pièges → 7 CTA. Avec les autres mouvements : hook, position, épisodes, tournants, lecture, pièges, CTA.
- **Slide 1 :** Hook. Le titre est le fait brut, dans les mots du média et attribué (champ `fait` de l'axe ; la date est dans la pastille source). La promesse est la question de l'axe, en mots courants, qui reprend un mot du titre (« Jusqu'où va le maintien de l'ordre avant de devenir « répression » ? »). Une ligne, `tagline`, dit ce que le carrousel donne (« Deux camps, leurs critères pour **placer la ligne**. »).
- **Slide 2 :** La position, dans le cadre du média : tout vient du texte, rien des connaissances générales. Le titre dit la thèse (46 caractères, un passage en or), le chapeau nomme les sources et leur statut (90 caractères ; « Selon quatre rapporteurs mandatés par l'ONU, qui ne parlent pas en son nom »), quatre lignes de détail (108 caractères) sous un bandeau qui dit qui parle (« Qui dit quoi » quand plusieurs sources sont citées ; jamais une formule qui fait parler une institution à la place de ses experts mandatés).
- **Slide 3 (`seuil`) :** un tableau de décision. Ses deux colonnes sont les deux pôles de la question de l'accroche (« Maintien de l'ordre » | « Répression »), séparés par une fissure dorée ; les issues de chaque ligne restent dans les mots du camp, rien n'est lu à leur place. Trois lignes, une par critère (nom en or avec son icône, question sur ce que le test regarde — « Qui est visé ? », « Par rapport aux violences ? », « Sur le droit de manifester ? » —, deux issues de 30 caractères au plus, en mots du camp ou en leur contraire direct). Dessous, un paragraphe jumeau du chapeau (« Pour Amnesty, sept signes d'un « glissement ». ») puis 2 à 7 petites cartes, un signe chacune : un nom court de 10 caractères au plus, la phrase explicite telle que le média l'énonce (elle reprend le nom : il y est mis en or et en gras, avec l'icône, sans répétition), une icône. Les deux camps n'emploient pas le même genre de critères (des critères avec issues / des signes d'une dérive) : la slide ne les aligne pas.
- **Slide 4 :** Les épisodes. De quatre à cinq événements des dix dernières années (douze au plus) que le public retient, à large couverture et à trace documentée, chacun avec une remarque d'une ligne (46 caractères) qui dit ce qui s'est passé, différente à chaque ligne. Le titre dit ce que le lecteur en fait quand l'axe a des critères (« Cinq épisodes à examiner ») ; le chapeau (92 caractères) cite un mot de chaque camp et invite à mettre les épisodes en parallèle avec leurs critères.
- **Slide 5 :** Les tournants. De trois à quatre lois, textes de doctrine ou prises de position publiques sur trente à cinquante ans (le plus ancien remonte à 25 ans au moins, 10 pour le mouvement `seuil`, le plus récent date des trois dernières années, un projet de loi compris, avec son statut), chacun avec une remarque d'une à deux lignes (84 caractères) qui dit ce que le texte a changé ; pour un texte en discussion, chaque thèse est attribuée à son camp.
- **Étiquettes (slides 4 et 5) :** un repère peut porter jusqu'à deux étiquettes, les noms des critères de la slide 3 (toutes en or, quel que soit le camp, avec leur icône). Une étiquette dit sur quoi porte un événement, jamais de quel côté il tombe : le lecteur le place lui-même. Une légende facultative (`key`) peut les expliquer.
- **Slide 6 :** Les pièges, « Quelques précautions avant de juger ». Chaque piège est un titre court et un texte de 92 caractères au plus, qui est une question OU une mise en garde, appuyée sur un fait de l'article : une étiquette n'est pas un verdict ; un texte n'est pas une pratique ; un mot fort n'est pas une mesure ; une sélection de cas et de textes.
- **Slide 7 :** CTA. La relance reprend la question finale de la slide de lecture, neutre, qui nomme les deux camps et « ailleurs » (« Selon vous, où passe la ligne : par un critère des rapporteurs, un signe d'Amnesty, ou ailleurs ? »).
- **Mouvement `forme` :** la slide de lecture est alors celle du premier deck, décrite ci-dessous.
- **Slide de lecture (`forme`) :** Rupture, continuité ou cycle ? — la slide de pensée critique, qui s'appuie sur les slides 3–4. Le chapeau (140 caractères au plus, trois lignes) est le paragraphe qui relie la slide aux deux frises : une seule phrase à l'impératif (« Pour trancher : comparez <la mesure> d'un épisode à l'autre, et voyez si <les lois / les règles budgétaires> peuvent l'expliquer » ; les épisodes de la slide 3 sont les points où l'on relève la mesure, les repères de la slide 4 sont nommés de leur propre mot et sont une explication possible de la tendance, jamais établie) ; les cartes restent génériques, sans répéter ce lien ( la mesure est nommée, jamais « sur la même mesure », et ramenée à l'unité quand elle porte sur des personnes, « par manifestant ») ; la mesure est **unique**, prise au niveau le plus large que le média revendique (un sous-groupe est une ventilation, jamais la mesure). Trois cartes, une par lecture, au format `hypothèse ? | test` : un pictogramme (marche, pente, vague), le nom de la lecture et son hypothèse posée en question sur une ligne (« Rupture : Le déficit change-t-il de cap en 2026 ? », 42 caractères au plus ; un « oui » donne raison à SA lecture : la continuité dit le prolongement, « Octobre prolonge-t-il la tendance ? », jamais « comme avant »), le test au conditionnel (100 caractères au plus, un passage en **gras** : ce qui distingue la lecture des deux autres — la trajectoire ou le saut, le prolongement, le retour —, jamais la mesure), accroché aux slides 3–4. Une seule ligne « Où regarder » avec une loupe, sous le chapeau, dit où trouver la série commune aux trois lectures (un ou deux organismes, jamais une URL, 48 caractères au plus). Les trois tests donnent des résultats différents sur la même série : la rupture regarde si le dernier épisode sort de la trajectoire des précédents (un saut, jamais un simple niveau record, que la continuité donne aussi), la continuité si la tendance se prolonge sans saut ni retour, le cycle le retour entre deux épisodes. Méthode générale, hors cadre ; aucun chiffre de tendance. La question finale n'est pas écrite sur la slide : la dernière slide et la légende la reprennent.
- **Vocabulaire :** un mot par idée, du hook à la légende : *critères* pour ce qu'emploie chaque camp, *signes* pour ceux du second camp, *étiquettes* pour les marques des frises, *ligne* pour la limite que la question cherche.
- **Étapes :** axe, position (la thèse, écrite avant les repères et la slide de lecture, qui s'appuient sur elle), tournants (noyau), épisodes, lecture, pièges, hook (la promesse et la ligne d'accroche ; son titre est le fait de l'axe) ; légende ensuite. `check` ne couvre pas ce format.
- **Visuel :** une frise verticale fine, dates en or, dont les lignes se répartissent sur la hauteur restante ; l'oiseau se perche sur le premier repère des frises et sur la première carte de la slide de lecture. Une seule photo ouvre et ferme le deck : `background.*`, à défaut `image.*` ou `cover.*`. Chaque champ de texte est plafonné en caractères pour tenir dans son nombre de lignes, quels que soient les mots ; un test de rendu au pire cas le garde.
- **Risques nommés :** tout ce qui n'est pas dans l'article (les épisodes, les textes, le statut d'un projet de loi, les noms courts des signes) vient des connaissances générales et doit être vérifié avant publication : aucune étape ne le contrôle. Une étiquette est une lecture de l'auteur du carrousel, pas un constat. Les chiffres de long terme sont ceux que le modèle invente le plus volontiers ; on s'en tient aux repères datés. Un rapprochement n'est pas une explication : le deck propose des comparaisons à vérifier, pas un récit.

### Archétype 5 : `trois_regards` (7 slides) — réalisé

- **Sujet :** un grand phénomène de société (logement, IA, natalité) que l'article traite par des témoignages et l'actualité politique, sous une seule discipline : le lecteur en retient un récit et un remède implicite.
- **Lentille :** la discipline. Le carrousel pose une grande question sur le sujet et montre comment la réponse change selon la discipline qu'on convoque, et laquelle l'article a convoquée.
- **Contexte :** slide 2 (ce que dit l'article, dans son cadre). **Critique :** slides 3–6 (les prismes, les tensions), hors cadre : des connaissances générales et les faits de l'article.
- **Outil de pensée critique :** la réponse à « que se passe-t-il, que faire ? » dépend de la discipline qu'on appelle. Chaque regard répond à la question **en entier**, comme une petite histoire causale ancrée dans le cas (une origine, un mécanisme, un amplificateur, ce qu'on en voit) ; sur trois sujets précis, les trois regards ne lisent pas le même fait de la même façon, et un indice dit où chercher de quoi départager. On ne classe jamais les regards.
- **Bloc de titre commun (slides 2 à 6) :** un bandeau, un titre centré (un passage en or permis), un chapeau de deux lignes qui **complète** le titre sans reprendre ses mots, puis une courte barre or. La question du carrousel n'est écrite que sur le hook, dans le chapeau de la position et dans la relance finale.
- **Slide 1 :** Hook (identique aux autres formats, photo comprise ; pastille sans durée). Le titre est **la question du carrousel** : une question large que chacun des trois prismes peut traiter (« D'où vient la crise du logement en Espagne ? »), pas la question plus étroite de l'article ; elle finit par « ? », sans « ». Promesse de forme fixe : « Trois regards sur <le sujet> ; à vous d'en juger. ».
- **Slide 2 :** La position — ce que dit l'article, dans son cadre, sur le modèle de la slide de position de `temps_long` : un bandeau (« Ce que dit l'article » par défaut), un titre avec un passage en or, un chapeau qui dit à quelle question plus étroite l'article répond, trois ou quatre cartes `libellé | texte` (la quatrième facultative). Chaque carte répond à **une question précise** : « Le déclencheur » (ce qui s'est passé, et quand), « Les causes avancées » (avec la source que l'article nomme), « Les réponses des acteurs » (qui fait ou dit quoi), « Les conséquences » (ce qui en découle). Les acteurs, les dates et les sources sont nommés ; citations au mot près, un chiffre seulement tel que l'article le donne, aucune prise de parti.
- **Slides 3–5 :** « Le prisme <nom> » — le nom et l'icône du prisme en bandeau ; en titre, la **réponse** de ce prisme à la question du carrousel (courte) ; dessous, un chapeau de deux lignes qui complète le titre (jamais une question, jamais la question du carrousel). Puis **quatre cartes aux rôles fixes**, que le rendu étiquette sur la ligne de la tête : **Origine** (ce qui a changé en premier), **Mécanisme** (comment cela devient un problème), **Amplificateur** (ce qui aggrave ou entretient), **Ce qu'on en voit** (le symptôme observable). Chaque carte : une **tête** (une affirmation courte et concrète qu'un lecteur pourrait contester) et une **réponse** en une phrase avec un lien de cause (« Quand le cabinet rural coûte plus cher, exercer dans un désert médical rapporte moins »), à la voix du regard, jamais comme un fait établi, jamais une question. Pas de ligne d'indice : les sources ont été retirées pour alléger la slide. Aucun repère ne marque le prisme du média (l'axe le garde comme contexte). Les trois slides nomment trois origines différentes. Jamais « ce que l'article oublie ». Chaque slide se comprend seule : une personne politique se désigne par sa fonction (« le gouvernement »), un parti ou un sigle s'écrit en toutes lettres la première fois, un titre dit la réponse en mots clairs ; chaque carte reste dans sa discipline (le symptôme économique est un indicateur de marché, pas un comportement de ménage), et l'amplificateur aggrave sans être un symptôme.
- **Slide 6 :** Les tensions — une **grille** : un titre neutre propre au sujet, un chapeau complémentaire, une ligne d'en-tête qui nomme les trois regards **une seule fois** (icône et nom, dans l'ordre de l'axe), à gauche trois **sujets précis du cas** (en gras), puis neuf cases : la **vue** de chaque prisme sur chaque sujet, en une courte proposition, **sans nommer la discipline** ; sous chaque ligne, un indice fin (« source en gras : ce qu'on y lit ») qui aiderait à départager. Aucun verdict, aucune recommandation, aucun « il faut ».
- **Slide 7 :** CTA ; la relance « Commentez — … » demande **quel regard manquait à la lecture de l'article du lecteur** et nomme les trois prismes (« entre l'économique, le politique et le sociologique, quel regard manquait à votre lecture de l'article ? »).
- **Les sept prismes :** économique (incitations, rareté, prix, coûts et qui les supporte), sociologique (normes, statuts, groupes, liens sociaux), juridique (cadre légal, droits, institutions, application), historique (précédents et trajectoire longue, des repères datés seulement), politique (rapports de force, mandats, coalitions, calendrier électoral), écologique (ressources, milieux, contraintes physiques), technologique (outils, infrastructures, données, automatisation). Chacun a son icône, sans nouvelle couleur. L'axe en retient trois, dont toujours celui du média ; quand aucun ne domine dans l'article, il marque le plus proche et le dit (signal).
- **Étapes :** `axe` (jamais affiché : la question du carrousel, celle de l'article, le sujet, les trois prismes, celui du média et la phrase qui l'ancre dans l'article, la question finale ; ses options sont des jeux de prismes ; contexte fixe des suivantes), `position`, `prismes` (une seule pause pour les slides 3–5 : on garde une option par prisme, `--pick p1b,p2a,p3c` ; `--more --prism p2` ne refait que ce prisme, les autres choix sont gardés (« ✔ gardée ») et le `--pick` suivant ne nomme que le prisme refait), `tensions`, `hook` ; légende ensuite. `fix` atteint `position.<champ>`, `prismes.<slot>.<champ>`, `tensions.<champ>` (par exemple `tensions.view2_3`). `check` ne couvre pas ce format.
- **Règles dures :** plafonds de caractères pour chaque champ affiché, gardés par des tests de rendu au pire cas ; trois prismes distincts du catalogue, celui du média parmi eux ; chaque chapeau (position exceptée) est une ligne, jamais une question ; question du carrousel, titre du hook et question finale en « ? » ; la réponse d'une carte de prisme est une phrase, jamais une question ; chaque chapeau de prisme, chaque réponse et chacune des neuf vues est obligatoire ; une vue ne contient pas le nom de sa propre discipline ; chaque indice a ses deux parties ; forme fixe de la promesse (une espace insécable ou une apostrophe ’ sont acceptées ; le rendu pose les espaces insécables) ; aucun mot accusateur ni aucune formule qui fait un reproche à l'article (« oublie », « ignore », « omet », « néglige », « ne dit pas ») hors « » ; aucun verbe prescriptif (« il faut », « il faudrait », « faut-il », « doit », « devrait ») sur les tensions ; aucune URL ni nom de domaine dans un indice ; **règle des chiffres** : sur la position, les prismes et les tensions, un nombre n'est permis que s'il est écrit dans l'article (une année, une date « 15 mai », « 1er » ou une référence « 12/2023 » passent toujours) ; dans la question du carrousel, seulement une année, une date ou une référence ; 4 hashtags.
- **Signaux (conseil) :** aucun prisme ne domine l'article ; une question finale avec « ou » (lecture binaire), qui classe les regards ou qui nomme moins de trois prismes ; un titre ou un chapeau (prismes, tensions) qui reprend la question du carrousel ; une réponse sans lien de cause (donc, parce que, quand, si, faute de, d'où, un deux-points…) ou qui répète sa tête ; une slide de prisme sans aucun mot de l'article ; deux têtes d'une slide qui commencent par le même mot ; le sujet répété dans deux cartes d'une slide ; deux prismes qui disent presque la même chose ; deux vues d'un même sujet presque identiques ; un titre de prisme qui nomme une personne ou un lieu (dire plutôt « le gouvernement ») ; un sigle jamais écrit en toutes lettres sur la slide (« Parti socialiste (PSOE) ») ; un passage entre « » de la position absent de la source ; une promesse dont le sujet n'est pas celui de l'axe.
- **Vérification :** après le choix des tensions, la source de chaque indice de la grille (avant « | ») est cherchée sur le web ; le résultat est un signal, jamais un blocage, et la recherche ne tourne pas avec `--no-api`. Elle est faite pour l'actualité : « aucun résultat » ne veut pas dire que la source n'existe pas, seulement qu'elle est à vérifier.
- **Perchoirs :** la première carte de chaque slide de 2 à 5 (la première ligne de la position comprise) et le bord haut de la grille (slide 6), le fil longeant ce bord, le titre au-dessus ; la première carte des prismes commence à la même hauteur d'une slide sœur à l'autre ; le fil traverse les perchoirs.
- **Anciens decks :** un deck de première version (matrice en slide 6) ou de révision 3 (« Les angles morts », questions et indices sur les cartes, note « regard du média ») se charge et se rend toujours avec ses anciens gabarits.
- **Distinction avec les voisins :** `grand_dossier` suit un texte dense dans tous ses moments ; ici on garde une seule question et on change de discipline pour y répondre. `cadrage_logique` suit la thèse d'un auteur ; ici l'article n'a pas forcément de thèse, il a un angle. `anatomie_chiffre` met à l'épreuve les lectures d'un chiffre ; ici, celles d'un phénomène, discipline par discipline.
- **Risques nommés :** (1) les slides 3–6 reposent sur des connaissances générales : un indice peut nommer une source fausse, ou lui prêter ce qu'elle ne publie pas ; la vérification web est un signal, pas une garantie ; (2) la question du carrousel est plus large que celle de l'article : la slide de position doit dire laquelle il traite ; (3) un prisme ne doit jamais se lire comme un reproche, ni une tension comme un verdict ; (4) quatre rôles par prisme poussent le modèle à répéter une même idée sous deux mots, ou à poser un symptôme à la place d'un amplificateur (signaux et exemples dans les prompts) ; (5) la réponse d'une carte de prisme peut sonner comme un fait établi : elle reste l'hypothèse du regard ; (6) les prismes n'ont été éprouvés que sur un seul article, l'article espagnol sur le logement ; l'écologique et le technologique restent à juger sur un autre texte.

### Archétype 6 : `cadrage_logique` (9 slides) — réalisé

- **Sujet :** tribunes, essais, éditoriaux, grands entretiens d'idées : tout texte qui défend une position.
- **Lentille :** analyser un article — le raisonnement, ses limites, et le choix qu'il laisse.
- **Contexte :** slides 2 à 5 (l'article, dans son cadre). **Critique :** slides 6 à 8 (hors cadre).
- **Outil de pensée critique :** que dit l'article, comment raisonne-t-il, que laisse-t-il de côté, et sur quelle prémisse repose le choix qu'il appelle ?
- **Slide 1 :** Hook ; le titre est l'affirmation centrale de l'auteur, **citée mot pour mot** entre « », signée ; une carte présente l'article (titre, éditeur · publication · date) ; promesse : « L'argument, ses angles morts : **à vous de trancher**. »
- **Slide 2 :** Le résumé — ce que dit l'article en quatre lignes : le constat, l'explication, la solution, ce qui est en jeu. Dans le cadre.
- **Slide 3 :** La logique — la thèse comme un fil de trois cartes (le point de départ, pourquoi, ce qui en découle), chacune avec un repère que donne l'article lui-même (une date, un exemple), jamais une conclusion. Dans le cadre.
- **Slide 4 :** Le moment — UN exemple de l'article cité mot pour mot, les mots clés en or, et une ligne qui le relie à la thèse. Dans le cadre.
- **Slide 5 :** La solution — les axes que propose l'article, un par ligne (quatre ou cinq). Dans le cadre.
- **Slide 6 :** Les limites — deux limites différentes de cette solution, chacune avec un repère à consulter (un organisme et ce qu'on y trouve, marqué « à vérifier »). Hors cadre.
- **Slide 7 :** Les leviers — trois leviers « en aval » qui vont au-delà de l'article, chacun avec sa condition ou son coût ; une note facultative. Hors cadre.
- **Slide 8 :** La boussole — une jauge entre deux positions d'une même variable, deux questions courtes avec leur pour et leur contre, puis la prémisse mise en question (« Et pourquoi donc **partager** ? ») : ce qui départage vraiment les deux voies, avec des lectures de poids égal.
- **Slide 9 :** CTA (celui de l'optimized, qui reprend la photo du hook).
- **Encadré de réflexe :** les slides 2 à 7 se terminent sur un encadré — une lentille, une question à se poser sur ce qu'on vient de lire (jamais la même d'une slide à l'autre), et où regarder sur la slide (une phrase, sans préfixe). L'oiseau s'y perche.
- **Étapes :** axe (l'arbitrage vers lequel tout est écrit, jamais affiché : une variable que la solution de l'article ne règle pas entièrement, deux positions, la thèse, la prémisse), résumé, logique, moment, solution, limites, leviers, boussole, hook ; légende ensuite. `check` ne couvre pas ce format ; `review` le relit.
- **Perchoirs :** l'encadré de réflexe (slides 2–7) et le curseur de la boussole. Pas de fil doré.
- **Anciens decks :** la version à 7 slides (constat, thèse, angle mort, dépassement, boussole) se charge et s'affiche toujours.

### Archétype 7 : `la_causalite` (6 slides) — à réaliser

- **Sujet :** études, enquêtes, articles de santé, d'éducation ou de société qui affirment un lien de cause à effet (« provoque », « à cause de », « responsable de », « grâce à »).
- **Lentille :** la causalité.
- **Contexte :** slides 2–3 (le lien affirmé, la preuve avancée, dans le cadre). **Critique :** slides 4–5.
- **Outil de pensée critique :** corrélation ou cause ? Quelles autres explications sont possibles, dans quel sens va le lien, et qu'est-ce qui l'établirait ?
- **Slide 1 :** Hook, titre = le lien affirmé par le média, entre « ». Promesse « Examiner un lien de cause à effet : … ».
- **Slide 2 :** Le lien affirmé — ce que le média relie à quoi (X, Y), le mécanisme qu'il propose, les chiffres tels que donnés. Dans le cadre.
- **Slide 3 :** La preuve avancée — ce sur quoi repose le lien : type de preuve (observation, comparaison, essai, témoignage), échantillon, groupe de comparaison, durée, en monospace (`valeur | libellé | comparaison`). Dans le cadre : si le texte ne le dit pas, on écrit « non précisé » plutôt que d'inventer.
- **Slide 4 :** Les autres explications — trois lectures possibles d'une même corrélation : le sens inverse (Y précède X), un facteur commun (Z agit sur les deux), le hasard ou la sélection de l'échantillon. Chacune formulée comme une possibilité à écarter, jamais comme un reproche fait à l'étude ; avec, pour chacune, où regarder. Hors cadre : aucun chiffre ajouté.
- **Slide 5 :** Ce qui établirait le lien — les preuves qui renforcent une conclusion causale (groupe témoin, avant/après une intervention, effet qui croît avec la dose, expérience naturelle, essai randomisé), avec celles que la source fournit (renvoi à la slide 3) et les organismes ou séries où les chercher. Hors cadre. Clôture par une question neutre : quelle preuve vous ferait changer d'avis, dans un sens ou dans l'autre ?
- **Slide 6 :** CTA, la relance reprend cette question.
- **Étapes :** autres explications (noyau), lien, preuve, ce qui établirait le lien, hook.
- **Visuel :** un petit schéma de flèches. La slide 4 montre X → Y et, en regard, les trois lectures (Y → X, Z → X et Y, hasard) ; l'oiseau se perche sur la flèche de la lecture lue. Slide 3 en monospace, comme `anatomie_chiffre`.
- **Distinction avec `anatomie_chiffre` :** celui-ci interroge la mesure (comment le chiffre a-t-il été obtenu ?), celui-là le lien (le chiffre prouve-t-il une cause ?).
- **Risques nommés :** (1) jamais « l'étude est faible » ni « le média confond » : le deck dit ce qu'il faudrait pour établir le lien, pas que la source échoue ; (2) il ne conclut ni à la cause ni à son absence ; (3) le modèle invente volontiers des détails d'étude (échantillon, méthode) : sans donnée dans la source, « non précisé » ; (4) si la source est elle-même un essai randomisé, les slides 4–5 changent de ton (limites de généralisation) et le choix de l'archétype est à revoir.

## 4. Arbre de décision

Ne regarde pas le sujet (écologie, économie, justice) mais la nature de la matière première : où est la friction principale du texte ?

```
1. L'article repose-t-il sur une mesure chiffrée, un sondage ou un classement ?
   ├─ OUI ──> anatomie_chiffre
   └─ NON ──> Question 2

2. La perspective du temps éclaire-t-elle la position défendue (nouveauté, tendance, glissement, retour affirmés, que des repères datés peuvent mettre à l'épreuve) ?
   ├─ OUI ──> temps_long
   └─ NON ──> Question 3

3. Quelle est la structure de l'argumentation ?
   ├─ Une thèse d'auteur, avec une recommandation forte ──> cadrage_logique
   ├─ Un arbitrage entre deux exigences respectables, sans thèse ──> le_dilemme
   ├─ Un phénomène de société complexe réduit à un seul prisme ──> trois_regards
   ├─ Un lien de cause à effet affirmé (« provoque », « à cause de ») ──> la_causalite
   └─ Une enquête d'envergure, dense, multi-dimensionnelle ──> grand_dossier
```

### Signaux par format

| Format | Indices dans le texte | Matière première | Test mental |
|---|---|---|---|
| `anatomie_chiffre` | Titre contenant un pourcentage, une somme, un classement (« 64 % des Français… ») | Étude, sondage IFOP/OpinionWay, rapport de l'Insee | Sans le chiffre, l'article perd-il sa raison d'être ? |
| `temps_long` | Vocabulaire de l'urgence ou du choc (« historique », « inédit ») ; affirmation de nouveauté, de tendance ou de retour (« glissement », « dérive ») sans série à l'appui ; fait divers ou déclaration de la veille | Dépêche AFP, couverture à chaud, réactions en chaîne, tribune sur une évolution | Des repères datés (épisodes, textes) permettraient-ils de mettre à l'épreuve la nouveauté, la tendance ou le glissement que l'article affirme ? |
| `cadrage_logique` | Verbes prescriptifs (« il faut », « nous devons »), première personne, signature d'un essayiste | Tribune, billet d'opinion, éditorial, chronique, grand entretien | L'auteur recommande-t-il une solution dont on peut nommer le risque ? |
| `le_dilemme` | « D'un côté / de l'autre », « sécurité ou liberté », controverses éthiques | Arbitrages de politique publique, bioéthique, régulation | Les deux camps ont-ils des arguments parfaitement défendables ? |
| `trois_regards` | Sujet systémique massif (logement, IA, natalité) traité sous un angle émotionnel ou anecdotique | Témoignages, articles « tendances », dossiers généralistes | Une seule discipline est-elle convoquée pour un problème complexe ? |
| `la_causalite` | « Provoque », « à cause de », « responsable de », « grâce à », « conduit à » ; titre qui promet un effet | Étude observationnelle, rapport, article de santé, d'éducation ou de société | Le lien de cause à effet est-il affirmé plus fort que la preuve fournie ? |
| `grand_dossier` | Plus de 2 000 mots, multiples sources, documents, calendrier long | Enquête d'investigation, rapport de la Cour des comptes ou du GIEC, livre-enquête | Le document est-il trop dense pour tenir dans une citation ou un graphique ? |

### En cas d'hésitation

Quand un article coche plusieurs cases (une tribune qui s'appuie sur une statistique) : si le chiffre n'est qu'un moyen au service d'une vision du monde, `cadrage_logique` ; si le chiffre fait lui-même débat (représentativité, mode de calcul, ce qu'il approche), `anatomie_chiffre` ; si le débat porte sur ce que le chiffre prouverait (une corrélation présentée comme une cause), `la_causalite`.
