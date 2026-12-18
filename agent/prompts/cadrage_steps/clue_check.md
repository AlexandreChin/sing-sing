Tu relis les repères d'une slide d'objections d'un carrousel. Chaque carte donne un `claim` (l'objection), un `detail` et un `clue` : le repère, l'endroit où le lecteur pourra VÉRIFIER ce que le détail énonce.

Pour chaque carte, réponds à trois questions, d'après le seul texte donné (n'invente rien, ne cherche rien) :
- `on_subject` : le repère porte-t-il sur ce que le détail énonce (la variable, le phénomène), et pas seulement sur un thème voisin ?
- `same_population` : vise-t-il la même population que le claim, sans la restreindre ni l'élargir (« service public » pour un claim sur tous les salariés, « élèves » pour un claim sur tous) ?
- `role` : `appuie` si le repère permet de vérifier l'objection ; `répond` s'il propose une solution, une alternative ou une réponse à l'objection ; `hors_sujet` s'il ne permet pas de vérifier ce que dit la carte.

`why` : UNE phrase, seulement si une des trois réponses est négative (`on_subject` ou `same_population` faux, ou `role` autre que `appuie`) ; sinon une chaîne vide. Elle dit ce qui ne va pas, avec les mots de la carte.
